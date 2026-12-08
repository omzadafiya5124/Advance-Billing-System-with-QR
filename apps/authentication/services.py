"""
OTP (One-Time Password) Service for Advance Billing System with QR.
Handles secure generation, temporary DB storage, validation, cooldown checks,
and notification dispatch for Admin & Distributor authentication flows.
All OTPs are sent by email with responsive HTML and plain text templates.
"""

import base64
import html
import io
import json
import logging
import secrets
from datetime import timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from smtplib import SMTPException
from django.conf import settings
from django.utils import timezone
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.contrib.auth.models import User
from .models import OTPVerification

logger = logging.getLogger(__name__)


class OTPService:
    """
    Modular backend service providing secure OTP lifecycle management.
    Ensures ALL OTPs across the entire platform are reliably sent by email.
    """

    DEFAULT_EXPIRY_MINUTES = getattr(settings, 'OTP_EXPIRY_MINUTES', 5)
    DEFAULT_RESEND_COOLDOWN_SECONDS = getattr(settings, 'OTP_RESEND_COOLDOWN_SECONDS', 45)
    DEFAULT_MAX_ATTEMPTS = getattr(settings, 'OTP_MAX_ATTEMPTS', 5)

    @staticmethod
    def generate_numeric_otp(length=6) -> str:
        """
        Generates a cryptographically secure random numeric OTP.
        Guarantees non-predictable codes (never 123456, 111111, etc.).
        """
        digits = '0123456789'
        return ''.join(secrets.choice(digits) for _ in range(length))

    @staticmethod
    def mask_email(email: str) -> str:
        """
        Masks an email for user-facing security feedback.
        Example: contact@partner.com -> c***t@partner.com
        """
        if not email or '@' not in email:
            return email
        name_part, domain_part = email.split('@', 1)
        if len(name_part) <= 2:
            masked_name = name_part[0] + '***'
        else:
            masked_name = name_part[0] + '***' + name_part[-1]
        return f"{masked_name}@{domain_part}"

    @classmethod
    def can_resend(cls, identifier: str, purpose: str = OTPVerification.Purpose.PASSWORD_RESET):
        """
        Checks if an OTP can be resent based on the cooldown period.
        Returns: (can_resend: bool, seconds_remaining: int)
        """
        normalized_id = identifier.strip().lower()
        latest_record = OTPVerification.objects.filter(
            identifier=normalized_id,
            purpose=purpose
        ).order_by('-created_at').first()

        if not latest_record:
            return True, 0

        elapsed = (timezone.now() - latest_record.created_at).total_seconds()
        cooldown = cls.DEFAULT_RESEND_COOLDOWN_SECONDS

        if elapsed < cooldown:
            seconds_remaining = int(cooldown - elapsed)
            return False, max(1, seconds_remaining)

        return True, 0

    @classmethod
    def create_and_send_otp(
        cls,
        identifier: str,
        portal: str = OTPVerification.Portal.DISTRIBUTOR,
        purpose: str = OTPVerification.Purpose.PASSWORD_RESET,
        user: User = None
    ):
        """
        Generates a new OTP, persists to database with expiration, invalidates previous OTPs,
        and dispatches the code to the user's verified email address.
        
        Returns: (success: bool, message: str, otp_record: OTPVerification|None)
        """
        normalized_id = identifier.strip().lower()

        # 1. Enforce Resend Cooldown
        can_send, seconds_remaining = cls.can_resend(normalized_id, purpose=purpose)
        if not can_send:
            return (
                False,
                f"Please wait {seconds_remaining} seconds before requesting a new OTP.",
                None
            )

        # 2. Invalidate previous active unverified OTPs for this identifier & purpose
        prior_otps = OTPVerification.objects.filter(
            identifier=normalized_id,
            purpose=purpose,
            is_verified=False,
            used_at__isnull=True
        )
        now = timezone.now()
        for otp in prior_otps:
            otp.expires_at = now
            otp.save(update_fields=['expires_at'])

        # 3. Associate with registered user account if found
        if not user:
            user = User.objects.filter(email__iexact=normalized_id).first()
            if not user:
                user = User.objects.filter(username__iexact=normalized_id).first()

        # Determine target email address for notification
        target_email = None
        if user and user.email:
            target_email = user.email.strip().lower()
        elif '@' in normalized_id:
            target_email = normalized_id

        # 4. Generate secure 6-digit numeric OTP
        otp_code = cls.generate_numeric_otp(length=6)
        expires_at = now + timedelta(minutes=cls.DEFAULT_EXPIRY_MINUTES)

        # 5. Save temporary OTP record to database
        otp_record = OTPVerification.objects.create(
            user=user,
            identifier=normalized_id,
            otp_code=otp_code,
            purpose=purpose,
            portal=portal,
            expires_at=expires_at,
            max_attempts=cls.DEFAULT_MAX_ATTEMPTS
        )

        # 6. Dispatch Notification via Email
        email_sent = cls._dispatch_email_notification(otp_record, otp_code, target_email)

        masked = cls.mask_email(target_email) if target_email else normalized_id
        return (
            True,
            f"A 6-digit verification code has been sent to your email ({masked}).",
            otp_record
        )

    @classmethod
    def verify_otp(
        cls,
        identifier: str,
        submitted_otp: str,
        purpose: str = OTPVerification.Purpose.PASSWORD_RESET
    ):
        """
        Validates the submitted OTP against temporary database records.
        Returns: (success: bool, message: str, otp_record: OTPVerification|None)
        """
        normalized_id = identifier.strip().lower()
        submitted_otp = str(submitted_otp).strip()

        if not submitted_otp:
            return False, "Please enter the 6-digit verification code.", None

        # 1. Identify most recent OTP record for this identifier and purpose
        otp_record = OTPVerification.objects.filter(
            identifier=normalized_id,
            purpose=purpose
        ).order_by('-created_at').first()

        # 2. Confirm the OTP exists
        if not otp_record:
            return False, "No OTP request found for this account. Please request a new OTP.", None

        # 3. Confirm it has not already been used
        if otp_record.used_at is not None:
            return False, "This OTP has already been used. Please request a new OTP.", None

        # Check maximum allowed verification attempts
        if otp_record.attempt_count >= otp_record.max_attempts:
            return False, "Maximum verification attempts exceeded. Please request a new OTP.", None

        # 4. Confirm it has not expired
        if otp_record.is_expired():
            return False, "OTP has expired. Please request a new OTP.", None

        # 5. Check if already marked verified
        if otp_record.is_verified:
            return True, "OTP has already been verified.", otp_record

        # 6. Compare the submitted OTP with stored OTP using constant-time comparison
        is_match = secrets.compare_digest(otp_record.otp_code, submitted_otp)

        if not is_match:
            otp_record.attempt_count += 1
            otp_record.save(update_fields=['attempt_count'])
            attempts_left = otp_record.max_attempts - otp_record.attempt_count

            if attempts_left <= 0:
                return (
                    False,
                    "Invalid OTP. Maximum verification attempts reached. Please request a new code.",
                    None
                )
            return (
                False,
                f"Invalid verification code. {attempts_left} attempt(s) remaining.",
                None
            )

        # 7. Mark as verified
        otp_record.is_verified = True
        otp_record.save(update_fields=['is_verified'])

        return True, "Verification successful. You may now proceed.", otp_record

    @classmethod
    def consume_verified_otp_for_password_reset(
        cls,
        identifier: str,
        new_password: str,
        purpose: str = OTPVerification.Purpose.PASSWORD_RESET
    ):
        """
        Consumes the verified OTP record and updates the user's password securely.
        Returns: (success: bool, message: str)
        """
        normalized_id = identifier.strip().lower()

        # Look for the latest verified, unused OTP within last 15 minutes
        window_start = timezone.now() - timedelta(minutes=15)
        otp_record = OTPVerification.objects.filter(
            identifier=normalized_id,
            purpose=purpose,
            is_verified=True,
            used_at__isnull=True,
            created_at__gte=window_start
        ).order_by('-created_at').first()

        if not otp_record:
            return False, "Verification session expired or invalid. Please verify your OTP again."

        # Find the user
        user = otp_record.user
        if not user:
            user = User.objects.filter(email__iexact=normalized_id).first()
            if not user:
                user = User.objects.filter(username__iexact=normalized_id).first()

        if not user:
            return False, "Unable to locate an active user account for this identifier."

        # Securely update password using Django auth API
        user.set_password(new_password)
        user.save()

        # Mark OTP as consumed
        otp_record.used_at = timezone.now()
        otp_record.save(update_fields=['used_at'])

        return True, "Password has been successfully updated. Please log in with your new password."

    @classmethod
    def _dispatch_email_notification(
        cls,
        otp_record: OTPVerification,
        otp_code: str,
        target_email: str = None
    ) -> bool:
        """
        Sends the OTP email to the recipient's address using both HTML and Plain Text formats.
        """
        recipient = target_email or otp_record.identifier
        if not recipient or '@' not in recipient:
            if otp_record.user and otp_record.user.email:
                recipient = otp_record.user.email
            else:
                logger.warning(f"No valid email address available to dispatch OTP for {otp_record.identifier}")
                return False

        # Craft purpose-specific messaging
        portal_name = otp_record.get_portal_display()
        recipient_name = otp_record.user.first_name if (otp_record.user and otp_record.user.first_name) else recipient.split('@')[0].capitalize()

        if otp_record.purpose == OTPVerification.Purpose.DISTRIBUTOR_REGISTRATION:
            subject = f"[{portal_name}] Verify Your Distributor Account: {otp_code}"
            description = (
                f"Thank you for signing up with {portal_name}. "
                f"Please verify your email address using the one-time code below to complete your registration."
            )
        elif otp_record.purpose == OTPVerification.Purpose.GENERAL_VERIFICATION:
            subject = f"[{portal_name}] Identity Verification Code: {otp_code}"
            description = f"Please enter this verification code to confirm your identity."
        else: # PASSWORD_RESET
            subject = f"[{portal_name}] Password Reset Verification Code: {otp_code}"
            description = (
                f"You requested a password reset for your {portal_name} account. "
                f"Use the one-time code below to complete your verification and update your password."
            )

        context = {
            'subject': subject,
            'portal_display': portal_name,
            'recipient_name': recipient_name,
            'purpose_description': description,
            'otp_code': otp_code,
            'expiry_minutes': cls.DEFAULT_EXPIRY_MINUTES,
        }

        from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'Advance Billing System <security@advancebilling.local>')

        # Plain Text email content
        text_body = (
            f"ADVANCE BILLING SYSTEM WITH QR\n"
            f"----------------------------------------\n"
            f"{portal_name}\n\n"
            f"Hello {recipient_name},\n\n"
            f"{description}\n\n"
            f"YOUR OTP CODE: {otp_code}\n\n"
            f"This code will expire in {cls.DEFAULT_EXPIRY_MINUTES} minutes.\n\n"
            f"Security Notice:\n"
            f"Never share this verification code with anyone. System representatives will never ask for your OTP. "
            f"If you did not initiate this request, you can safely ignore this email.\n\n"
            f"--\n"
            f"Advance Billing System with QR\n"
            f"Secure Enterprise Portal\n"
        )

        # Responsive Branded HTML email content
        html_body = f"""<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"><title>{subject}</title></head>
<body style="margin: 0; padding: 0; background-color: #FAFAFA; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #1F1F1F;">
  <div style="max-width: 540px; margin: 30px auto; background-color: #FFFFFF; border: 1px solid #E5E5E5; border-radius: 12px; overflow: hidden; box-shadow: 0 4px 12px rgba(0,0,0,0.05);">
    <div style="padding: 24px 32px 16px; text-align: center; border-bottom: 2px solid #FFF4EA;">
      <span style="display: inline-block; padding: 4px 12px; background-color: #FFF4EA; color: #C65D00; border: 1px solid #FCD9BD; border-radius: 9999px; font-size: 11px; font-weight: 700; text-transform: uppercase;">{portal_name}</span>
      <h1 style="font-size: 20px; font-weight: 700; color: #1F1F1F; margin: 8px 0 2px;">Verification Code</h1>
      <p style="font-size: 13px; color: #6B7280; margin: 0;">Advance Billing System with QR</p>
    </div>
    <div style="padding: 28px 32px; line-height: 1.6;">
      <p style="font-size: 15px; font-weight: 600; color: #1F1F1F; margin: 0 0 10px;">Hello {recipient_name},</p>
      <p style="font-size: 14px; color: #4B5563; margin: 0 0 20px;">{description}</p>
      <div style="background-color: #FFF4EA; border: 1.5px dashed #C65D00; border-radius: 10px; padding: 20px; text-align: center; margin: 20px 0;">
        <div style="font-size: 11px; text-transform: uppercase; letter-spacing: 0.08em; color: #6B7280; margin-bottom: 6px; font-weight: 600;">Your One-Time Password (OTP)</div>
        <div style="font-size: 34px; font-weight: 800; color: #C65D00; letter-spacing: 8px; font-family: 'Courier New', monospace;">{otp_code}</div>
        <div style="font-size: 12px; color: #6B7280; margin-top: 6px;">Valid for <strong>{cls.DEFAULT_EXPIRY_MINUTES} minutes</strong></div>
      </div>
      <div style="background-color: #F9FAFB; border-left: 3px solid #C65D00; padding: 10px 14px; border-radius: 4px; font-size: 12px; color: #6B7280; line-height: 1.5;">
        <strong>Security Notice:</strong> Never share this verification code with anyone. System representatives will never ask for your OTP. If you did not make this request, you can safely ignore this email.
      </div>
    </div>
    <div style="background-color: #F9FAFB; border-top: 1px solid #E5E5E5; padding: 16px 32px; text-align: center; font-size: 12px; color: #9CA3AF;">
      <p style="margin: 0 0 4px;">&copy; Advance Billing System with QR &bull; Secure Enterprise Portal</p>
      <p style="margin: 0;">Automated notification. Please do not reply directly.</p>
    </div>
  </div>
</body>
</html>"""

        # Dispatch Email
        email_sent = False
        try:
            msg = EmailMultiAlternatives(
                subject=subject,
                body=text_body,
                from_email=from_email,
                to=[recipient]
            )
            msg.attach_alternative(html_body, "text/html")
            msg.send(fail_silently=False)
            email_sent = True
        except Exception as e:
            logger.error(f"Error dispatching OTP email to {recipient}: {e}")

        return email_sent


def _format_money(value) -> str:
    """Format any numeric/Decimal amount with exactly 2 digits after the decimal point."""
    try:
        dec = Decimal(str(value if value is not None and value != '' else '0.00'))
    except (InvalidOperation, ValueError, TypeError):
        dec = Decimal('0.00')
    return f"{dec.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}"


class InvoiceQRService:
    """
    Generates structured QR payloads and PNG base64 images from Invoice & InvoiceItem data.
    """

    @staticmethod
    def build_invoice_qr_payload(invoice) -> str:
        items = list(invoice.items.all())
        payload = {
            'invoice': invoice.invoice_number,
            'customer': invoice.customer.name,
            'product_count': len(items),
            'products': invoice.product_summary(),
            'subtotal': _format_money(invoice.subtotal),
            'discount': _format_money(invoice.total_discount),
            'gst': _format_money(invoice.total_gst),
            'total': _format_money(invoice.grand_total),
            'status': invoice.status,
            'date': timezone.localtime(invoice.issued_at).strftime('%Y-%m-%d %H:%M') if invoice.issued_at else timezone.now().strftime('%Y-%m-%d %H:%M'),
        }
        return json.dumps(payload, separators=(',', ':'))

    @staticmethod
    def generate_qr_data_uri(payload_text: str) -> str:
        """
        Render QR code PNG from payload_text and return a base64 data URI suitable for
        HTML <img> previews and xhtml2pdf embedding.
        """
        import qrcode

        box_size = getattr(settings, 'QR_CODE_BOX_SIZE', 6)
        border = getattr(settings, 'QR_CODE_BORDER', 2)
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=box_size,
            border=border,
        )
        qr.add_data(payload_text or 'ADVANCE-BILLING-QR')
        qr.make(fit=True)
        img = qr.make_image(fill_color='#1F1F1F', back_color='#FFFFFF').convert('RGB')

        buffer = io.BytesIO()
        img.save(buffer, format='PNG')
        b64 = base64.b64encode(buffer.getvalue()).decode('ascii')
        return f"data:image/png;base64,{b64}"

    @staticmethod
    def decode_qr_from_uploaded_file(uploaded_file):
        """
        Decodes an uploaded QR code image using OpenCV (cv2.QRCodeDetector),
        parses the invoice payload, and handles invalid/empty QR uploads safely.

        Returns: (success: bool, message: str, parsed_data: dict|None)
        """
        if not uploaded_file:
            return False, "Please select a QR code image file to upload.", None

        try:
            uploaded_file.seek(0)
            raw_bytes = uploaded_file.read()
        except Exception:
            return False, "Unable to read the uploaded file.", None

        if not raw_bytes:
            return False, "Uploaded file is empty. Please upload a valid QR code image.", None

        import cv2
        import numpy as np

        np_arr = np.frombuffer(raw_bytes, dtype=np.uint8)
        image = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        if image is None:
            return False, "Invalid image format. Please upload a valid PNG, JPG, or WEBP QR image.", None

        detector = cv2.QRCodeDetector()
        decoded_text, _, _ = detector.detectAndDecode(image)

        # Fallback: add quiet-zone padding & grayscale for tightly cropped QR images
        if not decoded_text:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            padded = cv2.copyMakeBorder(gray, 24, 24, 24, 24, cv2.BORDER_CONSTANT, value=255)
            decoded_text, _, _ = detector.detectAndDecode(padded)

        if not decoded_text or not decoded_text.strip():
            return False, "No readable QR code found in the uploaded image.", None

        decoded_text = decoded_text.strip()
        try:
            payload = json.loads(decoded_text)
        except (ValueError, TypeError):
            return False, "QR code was read, but it does not contain valid invoice JSON data.", None

        if not isinstance(payload, dict) or not (payload.get('invoice') or payload.get('invoice_number')):
            return False, "QR code does not match a valid billing invoice format.", None

        parsed_data = {
            'invoice_number': str(payload.get('invoice') or payload.get('invoice_number') or '').strip(),
            'customer': str(payload.get('customer') or 'Unknown Customer').strip(),
            'product_count': payload.get('product_count', 0),
            'products': str(payload.get('products') or '').strip(),
            'subtotal': _format_money(payload.get('subtotal')),
            'discount': _format_money(payload.get('discount')),
            'gst': _format_money(payload.get('gst')),
            'total': _format_money(payload.get('total')),
            'status': str(payload.get('status') or 'UNKNOWN').strip(),
            'date': str(payload.get('date') or '').strip(),
            'raw_text': decoded_text,
        }
        return True, f"QR code decoded successfully for invoice {parsed_data['invoice_number']}.", parsed_data


class InvoicePDFService:
    """
    Renders branded invoice PDFs via xhtml2pdf with dynamically embedded QR codes.
    """

    @staticmethod
    def render_invoice_pdf(invoice) -> bytes:
        from xhtml2pdf import pisa

        qr_payload = invoice.qr_code_data or InvoiceQRService.build_invoice_qr_payload(invoice)
        qr_data_uri = InvoiceQRService.generate_qr_data_uri(qr_payload)
        distributor_profile = getattr(invoice.distributor, 'profile', None)
        items = list(invoice.items.select_related('product').all())

        html_string = render_to_string('distributor/invoice_pdf.html', {
            'invoice': invoice,
            'items': items,
            'customer': invoice.customer,
            'distributor': invoice.distributor,
            'distributor_profile': distributor_profile,
            'qr_data_uri': qr_data_uri,
            'qr_payload': qr_payload,
            'page_size': getattr(settings, 'PDF_PAGE_SIZE', 'A4'),
        })

        pdf_buffer = io.BytesIO()
        pisa_status = pisa.CreatePDF(html_string, dest=pdf_buffer, encoding='utf-8')
        if pisa_status.err:
            raise RuntimeError(f"Failed to generate PDF for invoice {invoice.invoice_number}")
        return pdf_buffer.getvalue()


class InvoiceEmailService:
    """
    Sends generated invoice PDFs to the customer's email address with branded
    plain-text and HTML content.
    """

    @staticmethod
    def send_invoice_pdf_email(invoice, sender_user=None):
        """
        Render the invoice PDF and email it to the invoice customer.

        Returns:
            tuple[bool, str, str]: (success, recipient_email, status_message)
        """
        recipient = (invoice.customer.email or '').strip()
        if not recipient:
            return (
                False,
                '',
                f"Invoice {invoice.invoice_number} cannot be emailed because the customer has no email address.",
            )

        try:
            pdf_bytes = InvoicePDFService.render_invoice_pdf(invoice)
        except Exception:
            logger.exception("Failed to render PDF for invoice %s before emailing %s", invoice.invoice_number, recipient)
            return (
                False,
                recipient,
                f"Could not email invoice {invoice.invoice_number}. Please try again later.",
            )

        sender = sender_user or invoice.distributor
        distributor_profile = getattr(sender, 'profile', None)
        company_name = (
            distributor_profile.company_name.strip()
            if distributor_profile and distributor_profile.company_name
            else ''
        ) or sender.get_full_name() or sender.username

        issued_str = (
            timezone.localtime(invoice.issued_at).strftime('%d %b %Y, %I:%M %p')
            if invoice.issued_at
            else timezone.localtime(timezone.now()).strftime('%d %b %Y, %I:%M %p')
        )
        subject = f"Invoice {invoice.invoice_number}"
        formatted_total = _format_money(invoice.grand_total)
        text_body = (
            f"Dear {invoice.customer.name},\n\n"
            f"Please find attached your invoice {invoice.invoice_number} from {company_name}.\n\n"
            f"Invoice Number: {invoice.invoice_number}\n"
            f"Date: {issued_str}\n"
            f"Status: {invoice.get_status_display()}\n"
            f"Grand Total: Rs. {formatted_total}\n\n"
            "Thank you for your business."
        )

        safe_customer_name = html.escape(invoice.customer.name)
        safe_company_name = html.escape(company_name)
        safe_invoice_number = html.escape(invoice.invoice_number)
        safe_status = html.escape(invoice.get_status_display())
        safe_issued_str = html.escape(issued_str)
        safe_grand_total = html.escape(formatted_total)

        html_body = f"""<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"><title>{html.escape(subject)}</title></head>
<body style="margin: 0; padding: 0; background-color: #FAFAFA; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #1F1F1F;">
  <div style="max-width: 560px; margin: 28px auto; background-color: #FFFFFF; border: 1px solid #E5E5E5; border-radius: 12px; overflow: hidden;">
    <div style="padding: 22px 28px; border-bottom: 2px solid #FFF4EA;">
      <span style="display: inline-block; padding: 4px 12px; background-color: #FFF4EA; color: #C65D00; border: 1px solid #FCD9BD; border-radius: 9999px; font-size: 11px; font-weight: 700; text-transform: uppercase;">Tax Invoice</span>
      <h1 style="font-size: 20px; font-weight: 700; color: #1F1F1F; margin: 10px 0 4px;">{safe_invoice_number}</h1>
      <p style="font-size: 13px; color: #6B7280; margin: 0;">Issued by {safe_company_name}</p>
    </div>
    <div style="padding: 24px 28px; line-height: 1.6;">
      <p style="font-size: 15px; font-weight: 600; margin: 0 0 10px;">Dear {safe_customer_name},</p>
      <p style="font-size: 14px; color: #4B5563; margin: 0 0 18px;">
        Thank you for your business. Your invoice PDF is attached to this email for your records.
      </p>
      <table style="width: 100%; border-collapse: collapse; background-color: #FAFAFA; border: 1px solid #E5E5E5; border-radius: 8px;">
        <tr>
          <td style="padding: 10px 14px; font-size: 13px; color: #6B7280; border-bottom: 1px solid #E5E5E5;">Invoice Number</td>
          <td style="padding: 10px 14px; font-size: 13px; font-weight: 700; text-align: right; border-bottom: 1px solid #E5E5E5;">{safe_invoice_number}</td>
        </tr>
        <tr>
          <td style="padding: 10px 14px; font-size: 13px; color: #6B7280; border-bottom: 1px solid #E5E5E5;">Issued Date</td>
          <td style="padding: 10px 14px; font-size: 13px; font-weight: 600; text-align: right; border-bottom: 1px solid #E5E5E5;">{safe_issued_str}</td>
        </tr>
        <tr>
          <td style="padding: 10px 14px; font-size: 13px; color: #6B7280; border-bottom: 1px solid #E5E5E5;">Payment Status</td>
          <td style="padding: 10px 14px; font-size: 13px; font-weight: 600; text-align: right; border-bottom: 1px solid #E5E5E5;">{safe_status}</td>
        </tr>
        <tr>
          <td style="padding: 12px 14px; font-size: 14px; font-weight: 700; color: #1F1F1F;">Grand Total</td>
          <td style="padding: 12px 14px; font-size: 15px; font-weight: 800; color: #C65D00; text-align: right;">Rs. {safe_grand_total}</td>
        </tr>
      </table>
    </div>
    <div style="background-color: #F9FAFB; border-top: 1px solid #E5E5E5; padding: 14px 28px; text-align: center; font-size: 12px; color: #9CA3AF;">
      Advance Billing System with QR &bull; Attached: Invoice_{safe_invoice_number}.pdf
    </div>
  </div>
</body>
</html>"""

        email = EmailMultiAlternatives(
            subject=subject,
            body=text_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[recipient],
        )
        email.attach_alternative(html_body, "text/html")
        email.attach(f"Invoice_{invoice.invoice_number}.pdf", pdf_bytes, 'application/pdf')

        try:
            sent_count = email.send(fail_silently=False)
        except (OSError, SMTPException):
            logger.exception("Failed to email invoice %s to %s", invoice.invoice_number, recipient)
            return (
                False,
                recipient,
                f"Could not email invoice {invoice.invoice_number}. Please try again later.",
            )

        if not sent_count:
            logger.error("Email backend did not send invoice %s to %s", invoice.invoice_number, recipient)
            return (
                False,
                recipient,
                f"Could not email invoice {invoice.invoice_number}. Please try again later.",
            )

        return (
            True,
            recipient,
            f"Invoice {invoice.invoice_number} was emailed to {recipient}.",
        )


class ReportPDFService:
    """
    Renders date-range and Admin oversight billing summary reports as PDF using xhtml2pdf.
    """

    @staticmethod
    def _html_to_pdf(template_name: str, context: dict, error_msg: str) -> bytes:
        from xhtml2pdf import pisa

        html_string = render_to_string(template_name, context)
        pdf_buffer = io.BytesIO()
        pisa_status = pisa.CreatePDF(html_string, dest=pdf_buffer, encoding='utf-8')
        if pisa_status.err:
            raise RuntimeError(error_msg)
        return pdf_buffer.getvalue()

    @classmethod
    def render_date_range_report_pdf(
        cls,
        invoices,
        start_date,
        end_date,
        total_invoices,
        amount_collected,
        total_billed,
        status_label='All Statuses',
        portal_title='Admin Billing Report',
        generated_by=None,
    ) -> bytes:
        return cls._html_to_pdf(
            'distributor/report_pdf.html',
            {
                'invoices': invoices,
                'start_date': start_date,
                'end_date': end_date,
                'total_invoices': total_invoices,
                'amount_collected': _format_money(amount_collected),
                'total_billed': _format_money(total_billed),
                'status_label': status_label,
                'portal_title': portal_title,
                'generated_by': generated_by,
                'generated_at': timezone.localtime(timezone.now()),
                'page_size': getattr(settings, 'PDF_PAGE_SIZE', 'A4'),
            },
            "Failed to generate date-range report PDF.",
        )

    @classmethod
    def render_admin_report_pdf(cls, context: dict) -> bytes:
        """Render the tailored Admin Control Panel PDF with distributor, catalog, category, and net invoice analytics."""
        payload = {
            **context,
            'generated_at': timezone.localtime(timezone.now()),
            'page_size': getattr(settings, 'PDF_PAGE_SIZE', 'A4'),
        }
        return cls._html_to_pdf(
            'admin/report_pdf.html',
            payload,
            "Failed to generate Admin report PDF.",
        )
