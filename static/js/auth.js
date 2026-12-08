/* ===================================================================
   Advance Billing System with QR - Authentication Utilities (Day 2)
   Features:
   - Password Visibility Toggles
   - 6-Digit OTP Auto-Focus, Backspace Navigation, & Paste Handler
   - Live OTP Resend Cooldown Countdown Timer
   - Distributor Registration Form Frontend Validation & Password Strength
   =================================================================== */

document.addEventListener('DOMContentLoaded', function () {

  // =================================================================
  // 1. PASSWORD VISIBILITY TOGGLE (Supports multiple password fields)
  // =================================================================
  const toggleButtons = document.querySelectorAll('[data-toggle="password"]');

  toggleButtons.forEach(function (button) {
    button.addEventListener('click', function (e) {
      e.preventDefault();
      // Target input by data-target attribute or adjacent/sibling input
      const targetId = button.getAttribute('data-target');
      let inputField = targetId ? document.getElementById(targetId) : null;
      if (!inputField) {
        inputField = button.parentElement.querySelector('input[type="password"], input[type="text"]');
      }

      if (!inputField) return;

      const isPassword = inputField.getAttribute('type') === 'password';
      const eyeIcon = button.querySelector('.icon-eye');
      const eyeSlashIcon = button.querySelector('.icon-eye-slash');

      if (isPassword) {
        inputField.setAttribute('type', 'text');
        button.setAttribute('aria-label', 'Hide password');
        button.setAttribute('title', 'Hide password');
        if (eyeIcon) eyeIcon.style.display = 'none';
        if (eyeSlashIcon) eyeSlashIcon.style.display = 'block';
      } else {
        inputField.setAttribute('type', 'password');
        button.setAttribute('aria-label', 'Show password');
        button.setAttribute('title', 'Show password');
        if (eyeIcon) eyeIcon.style.display = 'block';
        if (eyeSlashIcon) eyeSlashIcon.style.display = 'none';
      }
    });
  });

  // =================================================================
  // 2. 6-DIGIT OTP BOX HANDLING (TASK 1 & TASK 2)
  // =================================================================
  const otpGrid = document.querySelector('.otp-inputs-grid');
  if (otpGrid) {
    const digitBoxes = Array.from(otpGrid.querySelectorAll('.otp-digit-box'));
    const hiddenOtpInput = document.getElementById('hidden_otp_code');
    const verifyBtn = document.getElementById('btn-verify-otp');

    function syncOtpValue() {
      const otpValue = digitBoxes.map(box => box.value).join('');
      if (hiddenOtpInput) {
        hiddenOtpInput.value = otpValue;
      }
      if (verifyBtn) {
        verifyBtn.disabled = otpValue.length !== 6;
      }
    }

    digitBoxes.forEach(function (box, index) {
      // Focus first empty box on page load
      if (index === 0 && !box.value) {
        box.focus();
      }

      // Input event: only numeric digit, advance to next
      box.addEventListener('input', function (e) {
        const val = box.value.replace(/[^0-9]/g, '');
        box.value = val ? val.slice(-1) : '';

        if (box.value) {
          box.classList.add('is-filled');
          if (index < digitBoxes.length - 1) {
            digitBoxes[index + 1].focus();
          }
        } else {
          box.classList.remove('is-filled');
        }
        syncOtpValue();
      });

      // Keydown: handle Backspace and Arrow keys
      box.addEventListener('keydown', function (e) {
        if (e.key === 'Backspace') {
          if (!box.value && index > 0) {
            digitBoxes[index - 1].focus();
            digitBoxes[index - 1].value = '';
            digitBoxes[index - 1].classList.remove('is-filled');
            syncOtpValue();
          } else {
            box.value = '';
            box.classList.remove('is-filled');
            syncOtpValue();
          }
        } else if (e.key === 'ArrowLeft' && index > 0) {
          e.preventDefault();
          digitBoxes[index - 1].focus();
        } else if (e.key === 'ArrowRight' && index < digitBoxes.length - 1) {
          e.preventDefault();
          digitBoxes[index + 1].focus();
        }
      });

      // Paste event: distribute 6 digits across boxes
      box.addEventListener('paste', function (e) {
        e.preventDefault();
        const pastedData = (e.clipboardData || window.clipboardData).getData('text');
        const digits = pastedData.replace(/[^0-9]/g, '').slice(0, 6);

        if (digits.length > 0) {
          digits.split('').forEach((digit, i) => {
            if (digitBoxes[i]) {
              digitBoxes[i].value = digit;
              digitBoxes[i].classList.add('is-filled');
            }
          });
          const nextIndex = Math.min(digits.length, digitBoxes.length - 1);
          digitBoxes[nextIndex].focus();
          syncOtpValue();
        }
      });
    });

    syncOtpValue();
  }

  // =================================================================
  // 3. OTP RESEND COOLDOWN TIMER (TASK 1 & TASK 2)
  // =================================================================
  const resendContainer = document.getElementById('otp-resend-container');
  if (resendContainer) {
    const resendBtn = document.getElementById('btn-resend-otp');
    const timerDisplay = document.getElementById('resend-countdown-display');
    let secondsLeft = parseInt(resendContainer.getAttribute('data-cooldown') || '0', 10);
    let countdownInterval = null;

    function startTimer(duration) {
      secondsLeft = duration;
      if (resendBtn) resendBtn.style.display = 'none';
      if (timerDisplay) {
        timerDisplay.style.display = 'inline-flex';
        timerDisplay.querySelector('.seconds-count').textContent = secondsLeft;
      }

      clearInterval(countdownInterval);
      countdownInterval = setInterval(function () {
        secondsLeft -= 1;
        if (secondsLeft <= 0) {
          clearInterval(countdownInterval);
          if (timerDisplay) timerDisplay.style.display = 'none';
          if (resendBtn) {
            resendBtn.style.display = 'inline-block';
            resendBtn.disabled = false;
          }
        } else {
          if (timerDisplay) {
            timerDisplay.querySelector('.seconds-count').textContent = secondsLeft;
          }
        }
      }, 1000);
    }

    if (secondsLeft > 0) {
      startTimer(secondsLeft);
    } else {
      if (timerDisplay) timerDisplay.style.display = 'none';
      if (resendBtn) {
        resendBtn.style.display = 'inline-block';
        resendBtn.disabled = false;
      }
    }

    // Handle Resend Click via AJAX
    if (resendBtn) {
      resendBtn.addEventListener('click', function (e) {
        e.preventDefault();
        resendBtn.disabled = true;

        const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]')?.value || '';
        const resendUrl = resendBtn.getAttribute('data-url') || '/resend-otp/';

        fetch(resendUrl, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': csrfToken,
            'X-Requested-With': 'XMLHttpRequest'
          },
          body: JSON.stringify({})
        })
          .then(res => res.json())
          .then(data => {
            if (data.success) {
              // Display temporary success banner
              showDynamicAlert('success', data.message || 'New verification code has been dispatched.');
              const newCooldown = data.cooldown_seconds || 45;
              startTimer(newCooldown);
            } else {
              showDynamicAlert('error', data.message || 'Unable to resend OTP at this time.');
              resendBtn.disabled = false;
            }
          })
          .catch(() => {
            showDynamicAlert('error', 'Network error. Please try again.');
            resendBtn.disabled = false;
          });
      });
    }
  }

  // Dynamic alert injector
  function showDynamicAlert(type, message) {
    let msgContainer = document.querySelector('.messages-container');
    if (!msgContainer) {
      msgContainer = document.createElement('div');
      msgContainer.className = 'messages-container';
      const form = document.querySelector('form');
      if (form) form.parentNode.insertBefore(msgContainer, form);
    }

    const alertBox = document.createElement('div');
    alertBox.className = `alert alert-${type}`;
    alertBox.innerHTML = `
      <svg class="alert-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        ${type === 'success' 
          ? '<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"></path>'
          : '<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path>'}
      </svg>
      <span>${message}</span>
    `;
    msgContainer.prepend(alertBox);
  }

  // =================================================================
  // 4. DISTRIBUTOR REGISTRATION FRONTEND VALIDATION (TASK 3)
  // =================================================================
  const regForm = document.getElementById('distributor-registration-form');
  if (regForm) {
    const fullNameInput = document.getElementById('reg_full_name');
    const emailInput = document.getElementById('reg_email');
    const phoneInput = document.getElementById('reg_phone');
    const passwordInput = document.getElementById('reg_password');

    // Password strength meters
    const strengthSegments = document.querySelectorAll('.strength-segment');
    const strengthLabel = document.getElementById('strength-text');
    const ruleLength = document.getElementById('rule-length');
    const ruleLetter = document.getElementById('rule-letter');
    const ruleNumber = document.getElementById('rule-number');

    // Field Error helpers
    function setFieldError(input, errorElementId, message) {
      input.classList.remove('is-valid');
      input.classList.add('is-invalid');
      const errEl = document.getElementById(errorElementId);
      if (errEl) {
        errEl.textContent = message;
        errEl.classList.add('visible');
      }
    }

    function clearFieldError(input, errorElementId) {
      input.classList.remove('is-invalid');
      input.classList.add('is-valid');
      const errEl = document.getElementById(errorElementId);
      if (errEl) {
        errEl.textContent = '';
        errEl.classList.remove('visible');
      }
    }

    // 1. Full Name Validation (alphabetic characters & spaces only; no numbers)
    function validateFullName() {
      const val = fullNameInput.value.trim();
      if (!val) {
        setFieldError(fullNameInput, 'error-reg-full-name', 'Full name is required.');
        return false;
      }
      if (val.length < 2) {
        setFieldError(fullNameInput, 'error-reg-full-name', 'Full name must be at least 2 characters.');
        return false;
      }
      if (!/^[A-Za-z\s]+$/.test(val)) {
        setFieldError(fullNameInput, 'error-reg-full-name', 'Full name must contain only alphabetic characters (numbers and special characters are not allowed).');
        return false;
      }
      clearFieldError(fullNameInput, 'error-reg-full-name');
      return true;
    }

    // 2. Email Validation
    function validateEmail() {
      const val = emailInput.value.trim();
      const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
      if (!val) {
        setFieldError(emailInput, 'error-reg-email', 'Email address is required.');
        return false;
      }
      if (!emailRegex.test(val)) {
        setFieldError(emailInput, 'error-reg-email', 'Please enter a valid email address (e.g. name@company.com).');
        return false;
      }
      clearFieldError(emailInput, 'error-reg-email');
      return true;
    }

    // 3. Phone Validation (strictly 10 numeric digits, no characters)
    function validatePhone() {
      const val = phoneInput.value.trim();
      if (!val) {
        setFieldError(phoneInput, 'error-reg-phone', 'Phone number is required.');
        return false;
      }
      if (!/^\d{10}$/.test(val)) {
        setFieldError(phoneInput, 'error-reg-phone', 'Please enter a valid phone number (exactly 10 numeric digits, no letters or symbols).');
        return false;
      }
      clearFieldError(phoneInput, 'error-reg-phone');
      return true;
    }

    // 4. Password Strength & Validation
    function evaluatePassword(password) {
      let score = 0;
      if (!password) return score;

      const hasLength = password.length >= 8;
      const hasLetter = /[a-zA-Z]/.test(password);
      const hasNumber = /[0-9]/.test(password);
      const hasSpecial = /[^a-zA-Z0-9]/.test(password);

      // Update rule checklist icons
      if (ruleLength) {
        ruleLength.classList.toggle('rule-passed', hasLength);
      }
      if (ruleLetter) {
        ruleLetter.classList.toggle('rule-passed', hasLetter);
      }
      if (ruleNumber) {
        ruleNumber.classList.toggle('rule-passed', hasNumber);
      }

      if (hasLength) score++;
      if (hasLetter && hasNumber) score++;
      if (password.length >= 10) score++;
      if (hasSpecial) score++;

      return score;
    }

    function updateStrengthMeter(score) {
      if (!strengthSegments.length) return;

      strengthSegments.forEach(seg => {
        seg.className = 'strength-segment';
      });

      const labelMap = {
        0: { text: '', class: '' },
        1: { text: 'Weak', class: 'active-weak' },
        2: { text: 'Fair', class: 'active-medium' },
        3: { text: 'Good', class: 'active-strong' },
        4: { text: 'Strong', class: 'active-great' }
      };

      const current = labelMap[score] || labelMap[0];

      for (let i = 0; i < score; i++) {
        if (strengthSegments[i]) {
          strengthSegments[i].classList.add(current.class);
        }
      }

      if (strengthLabel) {
        strengthLabel.textContent = current.text;
      }
    }

    function validatePassword() {
      const val = passwordInput.value;
      if (!val) {
        setFieldError(passwordInput, 'error-reg-password', 'Password is required.');
        updateStrengthMeter(0);
        return false;
      }
      if (val.length < 8) {
        setFieldError(passwordInput, 'error-reg-password', 'Password must be at least 8 characters.');
        updateStrengthMeter(evaluatePassword(val));
        return false;
      }

      const score = evaluatePassword(val);
      updateStrengthMeter(score);
      clearFieldError(passwordInput, 'error-reg-password');
      return true;
    }

    // Event Listeners for Live Feedback & Input Filtering
    fullNameInput.addEventListener('blur', validateFullName);
    fullNameInput.addEventListener('input', function () {
      const sanitized = fullNameInput.value.replace(/[^A-Za-z\s]/g, '');
      if (fullNameInput.value !== sanitized) {
        fullNameInput.value = sanitized;
        setFieldError(fullNameInput, 'error-reg-full-name', 'Full name must contain only alphabetic characters (numbers and special characters are not allowed).');
      } else if (fullNameInput.classList.contains('is-invalid')) {
        validateFullName();
      }
    });

    emailInput.addEventListener('blur', validateEmail);
    emailInput.addEventListener('input', function () {
      if (emailInput.classList.contains('is-invalid')) validateEmail();
    });

    phoneInput.addEventListener('blur', validatePhone);
    phoneInput.addEventListener('input', function () {
      const sanitized = phoneInput.value.replace(/\D/g, '').slice(0, 10);
      if (phoneInput.value !== sanitized) {
        phoneInput.value = sanitized;
        setFieldError(phoneInput, 'error-reg-phone', 'Please enter a valid phone number (exactly 10 numeric digits, no letters or symbols).');
      } else if (phoneInput.classList.contains('is-invalid')) {
        validatePhone();
      }
    });

    passwordInput.addEventListener('input', function () {
      validatePassword();
    });
    passwordInput.addEventListener('blur', validatePassword);

    // Form Submission Gate
    regForm.addEventListener('submit', function (e) {
      const isNameValid = validateFullName();
      const isEmailValid = validateEmail();
      const isPhoneValid = validatePhone();
      const isPassValid = validatePassword();

      if (!isNameValid || !isEmailValid || !isPhoneValid || !isPassValid) {
        e.preventDefault();
        // Focus first invalid input
        const firstInvalid = regForm.querySelector('.form-input.is-invalid');
        if (firstInvalid) firstInvalid.focus();
      }
    });
  }

  // =================================================================
  // 5. DISMISSIBLE ALERTS & ADD CUSTOMER FORM VALIDATION
  // =================================================================
  document.querySelectorAll('[data-dismiss-alert]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      const alertEl = btn.closest('.alert');
      if (alertEl) alertEl.remove();
    });
  });

  const customerForm = document.getElementById('add-customer-form');
  if (customerForm) {
    const custName = document.getElementById('cust_name');
    const custEmail = document.getElementById('cust_email');
    const custPhone = document.getElementById('cust_phone');
    const custAddress = document.getElementById('cust_address');
    const custPostal = document.getElementById('cust_postal_code');
    const custGst = document.getElementById('cust_gst_number');

    function setCustomerError(input, errorId, message) {
      if (!input) return false;
      input.classList.remove('is-valid');
      input.classList.add('is-invalid');
      const errEl = document.getElementById(errorId);
      if (errEl) {
        const span = errEl.querySelector('span');
        if (span) span.textContent = message;
        else errEl.textContent = message;
        errEl.classList.add('visible');
      }
      return false;
    }

    function clearCustomerError(input, errorId, markValid) {
      if (!input) return true;
      input.classList.remove('is-invalid');
      if (markValid) input.classList.add('is-valid');
      else input.classList.remove('is-valid');
      const errEl = document.getElementById(errorId);
      if (errEl) {
        const span = errEl.querySelector('span');
        if (span) span.textContent = '';
        else errEl.textContent = '';
        errEl.classList.remove('visible');
      }
      return true;
    }

    function validateCustName() {
      const val = custName.value.trim();
      if (!val) return setCustomerError(custName, 'error-cust-name', 'Customer name is required.');
      if (val.length < 2) return setCustomerError(custName, 'error-cust-name', 'Customer name must be at least 2 characters long.');
      if (!/[a-zA-Z]/.test(val)) return setCustomerError(custName, 'error-cust-name', 'Customer name must contain letters.');
      return clearCustomerError(custName, 'error-cust-name', true);
    }

    function validateCustEmail() {
      const val = custEmail.value.trim();
      if (!val) return setCustomerError(custEmail, 'error-cust-email', 'Email address is required.');
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(val)) return setCustomerError(custEmail, 'error-cust-email', 'Enter a valid email address.');
      return clearCustomerError(custEmail, 'error-cust-email', true);
    }

    function validateCustPhone() {
      const val = custPhone.value.trim();
      const digitsOnly = val.replace(/[\s\-\(\)\+]/g, '');
      if (!val) return setCustomerError(custPhone, 'error-cust-phone', 'Phone number is required.');
      if (!/^\d{7,15}$/.test(digitsOnly)) return setCustomerError(custPhone, 'error-cust-phone', 'Please enter a valid phone number (7 to 15 digits).');
      return clearCustomerError(custPhone, 'error-cust-phone', true);
    }

    function validateCustAddress() {
      const val = custAddress.value.trim();
      if (!val) return setCustomerError(custAddress, 'error-cust-address', 'Address is required.');
      if (val.length < 5) return setCustomerError(custAddress, 'error-cust-address', 'Please enter a complete address (at least 5 characters).');
      return clearCustomerError(custAddress, 'error-cust-address', true);
    }

    function validateCustPostal() {
      if (!custPostal) return true;
      const val = custPostal.value.trim();
      if (!val) return clearCustomerError(custPostal, 'error-cust-postal', false);
      if (!/^[A-Za-z0-9\s\-]{4,10}$/.test(val)) return setCustomerError(custPostal, 'error-cust-postal', 'Please enter a valid postal/ZIP code (4 to 10 characters).');
      return clearCustomerError(custPostal, 'error-cust-postal', true);
    }

    function validateCustGst() {
      if (!custGst) return true;
      const val = custGst.value.trim().toUpperCase();
      if (!val) return clearCustomerError(custGst, 'error-cust-gst', false);
      if (!/^[A-Z0-9]{5,20}$/.test(val)) return setCustomerError(custGst, 'error-cust-gst', 'GST / Tax ID must be 5 to 20 alphanumeric characters.');
      return clearCustomerError(custGst, 'error-cust-gst', true);
    }

    [
      [custName, validateCustName],
      [custEmail, validateCustEmail],
      [custPhone, validateCustPhone],
      [custAddress, validateCustAddress],
      [custPostal, validateCustPostal],
      [custGst, validateCustGst]
    ].forEach(function ([el, fn]) {
      if (!el) return;
      el.addEventListener('blur', fn);
      el.addEventListener('input', function () {
        if (el.classList.contains('is-invalid')) fn();
      });
    });

    customerForm.addEventListener('submit', function (e) {
      const ok = validateCustName() & validateCustEmail() & validateCustPhone() & validateCustAddress() & validateCustPostal() & validateCustGst();
      if (!ok) {
        e.preventDefault();
        const firstInvalid = customerForm.querySelector('.form-input.is-invalid');
        if (firstInvalid) firstInvalid.focus();
      }
    });
  }

  // =================================================================
  // 6. SHARED VALIDATION HELPERS FOR PROFILE EDIT & PRODUCT FORMS
  // =================================================================
  function setInlineError(input, errorId, message) {
    if (!input) return false;
    input.classList.remove('is-valid');
    input.classList.add('is-invalid');
    const errEl = document.getElementById(errorId);
    if (errEl) {
      const span = errEl.querySelector('span');
      if (span) span.textContent = message;
      else errEl.textContent = message;
      errEl.classList.add('visible');
    }
    return false;
  }

  function clearInlineError(input, errorId, markValid) {
    if (!input) return true;
    input.classList.remove('is-invalid');
    if (markValid) input.classList.add('is-valid');
    else input.classList.remove('is-valid');
    const errEl = document.getElementById(errorId);
    if (errEl) {
      const span = errEl.querySelector('span');
      if (span) span.textContent = '';
      else errEl.textContent = '';
      errEl.classList.remove('visible');
    }
    return true;
  }

  function bindValidation(rules) {
    rules.forEach(function ([el, fn]) {
      if (!el) return;
      el.addEventListener('blur', fn);
      el.addEventListener('input', function () {
        if (el.classList.contains('is-invalid')) fn();
      });
    });
  }

  // =================================================================
  // 7. DISTRIBUTOR PROFILE EDIT VALIDATION
  // =================================================================
  const profileEditForm = document.getElementById('edit-profile-form');
  if (profileEditForm) {
    const profName = document.getElementById('prof_full_name');
    const profEmail = document.getElementById('prof_email');
    const profPhone = document.getElementById('prof_phone');
    const profGst = document.getElementById('prof_gst_number');

    function validateProfName() {
      const val = profName.value.trim();
      if (!val) return setInlineError(profName, 'error-prof-name', 'Full name is required.');
      if (val.length < 2) return setInlineError(profName, 'error-prof-name', 'Full name must be at least 2 characters long.');
      if (!/[a-zA-Z]/.test(val)) return setInlineError(profName, 'error-prof-name', 'Full name must contain letters.');
      return clearInlineError(profName, 'error-prof-name', true);
    }

    function validateProfEmail() {
      const val = profEmail.value.trim();
      if (!val) return setInlineError(profEmail, 'error-prof-email', 'Email address is required.');
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(val)) return setInlineError(profEmail, 'error-prof-email', 'Enter a valid email address.');
      return clearInlineError(profEmail, 'error-prof-email', true);
    }

    function validateProfPhone() {
      const val = profPhone.value.trim();
      const digitsOnly = val.replace(/[\s\-\(\)\+]/g, '');
      if (!val) return setInlineError(profPhone, 'error-prof-phone', 'Phone number is required.');
      if (!/^\d{7,15}$/.test(digitsOnly)) return setInlineError(profPhone, 'error-prof-phone', 'Please enter a valid phone number (7 to 15 digits).');
      return clearInlineError(profPhone, 'error-prof-phone', true);
    }

    function validateProfGst() {
      if (!profGst) return true;
      const val = profGst.value.trim().toUpperCase();
      if (!val) return clearInlineError(profGst, 'error-prof-gst', false);
      if (!/^[A-Z0-9]{5,20}$/.test(val)) return setInlineError(profGst, 'error-prof-gst', 'GST / Tax ID must be 5 to 20 alphanumeric characters.');
      return clearInlineError(profGst, 'error-prof-gst', true);
    }

    bindValidation([
      [profName, validateProfName],
      [profEmail, validateProfEmail],
      [profPhone, validateProfPhone],
      [profGst, validateProfGst]
    ]);

    profileEditForm.addEventListener('submit', function (e) {
      const ok = validateProfName() & validateProfEmail() & validateProfPhone() & validateProfGst();
      if (!ok) {
        e.preventDefault();
        const firstInvalid = profileEditForm.querySelector('.form-input.is-invalid');
        if (firstInvalid) firstInvalid.focus();
      }
    });
  }

  // =================================================================
  // 8. PRODUCT ADD / EDIT VALIDATION & LIVE GST PREVIEW
  // =================================================================
  const productForm = document.getElementById('product-form');
  if (productForm) {
    const prodName = document.getElementById('prod_name');
    const prodCategory = document.getElementById('prod_category');
    const prodPrice = document.getElementById('prod_price');
    const prodStock = document.getElementById('prod_stock');
    const prodGst = document.getElementById('prod_gst_rate');
    const prodHsn = document.getElementById('prod_hsn_code');
    const gstPreviewEl = document.getElementById('product-gst-preview');

    function updateGstPreview() {
      if (!gstPreviewEl || !prodPrice || !prodGst) return;
      const price = parseFloat(prodPrice.value);
      const gst = parseFloat(prodGst.value || '0');
      if (!isNaN(price) && price > 0 && !isNaN(gst) && gst >= 0 && gst <= 100) {
        const gstAmt = (price * gst) / 100;
        const total = price + gstAmt;
        gstPreviewEl.innerHTML = `<span>GST Amount: <strong>&#8377;${gstAmt.toFixed(2)}</strong></span><span>Final Price (incl. GST): <strong>&#8377;${total.toFixed(2)}</strong></span>`;
      } else {
        gstPreviewEl.innerHTML = `<span>Enter valid price &amp; GST rate to preview final billing price.</span>`;
      }
    }

    function validateProdName() {
      const val = prodName.value.trim();
      if (!val) return setInlineError(prodName, 'error-prod-name', 'Product name is required.');
      if (val.length < 2) return setInlineError(prodName, 'error-prod-name', 'Product name must be at least 2 characters long.');
      if (!/[a-zA-Z0-9]/.test(val)) return setInlineError(prodName, 'error-prod-name', 'Product name must contain letters or numbers.');
      return clearInlineError(prodName, 'error-prod-name', true);
    }

    function validateProdCategory() {
      const val = prodCategory.value.trim();
      if (!val) return setInlineError(prodCategory, 'error-prod-category', 'Product category is required.');
      if (val.length < 2) return setInlineError(prodCategory, 'error-prod-category', 'Category must be at least 2 characters long.');
      return clearInlineError(prodCategory, 'error-prod-category', true);
    }

    function validateProdPrice() {
      const raw = prodPrice.value.trim();
      const val = parseFloat(raw);
      if (!raw) return setInlineError(prodPrice, 'error-prod-price', 'Price is required.');
      if (isNaN(val) || val <= 0) return setInlineError(prodPrice, 'error-prod-price', 'Price must be greater than 0.');
      return clearInlineError(prodPrice, 'error-prod-price', true);
    }

    function validateProdStock() {
      const raw = prodStock.value.trim();
      const val = Number(raw);
      if (!raw) return setInlineError(prodStock, 'error-prod-stock', 'Stock quantity is required.');
      if (!Number.isInteger(val) || val < 0) return setInlineError(prodStock, 'error-prod-stock', 'Stock cannot be negative.');
      return clearInlineError(prodStock, 'error-prod-stock', true);
    }

    function validateProdGst() {
      const raw = prodGst.value.trim();
      const val = parseFloat(raw);
      if (!raw) return setInlineError(prodGst, 'error-prod-gst', 'GST rate is required.');
      if (isNaN(val) || val < 0 || val > 100) return setInlineError(prodGst, 'error-prod-gst', 'GST rate must be between 0% and 100%.');
      return clearInlineError(prodGst, 'error-prod-gst', true);
    }

    function validateProdHsn() {
      if (!prodHsn) return true;
      const val = prodHsn.value.trim().toUpperCase();
      if (!val) return clearInlineError(prodHsn, 'error-prod-hsn', false);
      if (!/^[A-Z0-9]{2,20}$/.test(val)) return setInlineError(prodHsn, 'error-prod-hsn', 'HSN / SAC code must be 2 to 20 alphanumeric characters.');
      return clearInlineError(prodHsn, 'error-prod-hsn', true);
    }

    bindValidation([
      [prodName, validateProdName],
      [prodCategory, validateProdCategory],
      [prodPrice, validateProdPrice],
      [prodStock, validateProdStock],
      [prodGst, validateProdGst],
      [prodHsn, validateProdHsn]
    ]);

    if (prodPrice) prodPrice.addEventListener('input', updateGstPreview);
    if (prodGst) prodGst.addEventListener('input', updateGstPreview);
    updateGstPreview();

    productForm.addEventListener('submit', function (e) {
      const ok = validateProdName() & validateProdCategory() & validateProdPrice() & validateProdStock() & validateProdGst() & validateProdHsn();
      if (!ok) {
        e.preventDefault();
        const firstInvalid = productForm.querySelector('.form-input.is-invalid');
        if (firstInvalid) firstInvalid.focus();
      }
    });
  }

  // =================================================================
  // 9. DELETE CONFIRMATION MODAL POPUP (CUSTOMERS & PRODUCTS)
  // =================================================================
  const deleteModal = document.getElementById('delete-confirm-modal');
  if (deleteModal) {
    const deleteForm = document.getElementById('delete-confirm-form');
    const modalItemName = document.getElementById('delete-modal-item-name');
    const modalEntityType = document.getElementById('delete-modal-entity-type');
    const cancelBtns = deleteModal.querySelectorAll('[data-close-modal]');

    function closeModal() {
      deleteModal.classList.remove('is-open');
      deleteModal.setAttribute('aria-hidden', 'true');
    }

    document.querySelectorAll('[data-confirm-delete]').forEach(function (trigger) {
      trigger.addEventListener('click', function () {
        const actionUrl = trigger.getAttribute('data-delete-url');
        const itemName = trigger.getAttribute('data-item-name') || 'this record';
        const entityType = trigger.getAttribute('data-entity-type') || 'record';

        if (deleteForm && actionUrl) deleteForm.setAttribute('action', actionUrl);
        if (modalItemName) modalItemName.textContent = itemName;
        if (modalEntityType) modalEntityType.textContent = entityType;

        deleteModal.classList.add('is-open');
        deleteModal.setAttribute('aria-hidden', 'false');
      });
    });

    cancelBtns.forEach(function (btn) {
      btn.addEventListener('click', closeModal);
    });

    deleteModal.addEventListener('click', function (e) {
      if (e.target === deleteModal) closeModal();
    });

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && deleteModal.classList.contains('is-open')) {
        closeModal();
      }
    });
  }

  // =================================================================
  // 10. DISTRIBUTOR WORKSPACE SIDEBAR TOGGLE (DESKTOP + MOBILE)
  // =================================================================
  const appShell = document.getElementById('app-shell');
  const sidebarToggleBtn = document.getElementById('sidebar-toggle-btn');
  const sidebarCloseMobile = document.getElementById('sidebar-close-mobile');
  const sidebarBackdrop = document.getElementById('sidebar-backdrop');

  if (appShell && sidebarToggleBtn) {
    function isMobileViewport() {
      return window.innerWidth <= 960;
    }

    sidebarToggleBtn.addEventListener('click', function () {
      if (isMobileViewport()) {
        appShell.classList.toggle('sidebar-mobile-open');
      } else {
        appShell.classList.toggle('sidebar-collapsed');
      }
    });

    if (sidebarCloseMobile) {
      sidebarCloseMobile.addEventListener('click', function () {
        appShell.classList.remove('sidebar-mobile-open');
      });
    }

    if (sidebarBackdrop) {
      sidebarBackdrop.addEventListener('click', function () {
        appShell.classList.remove('sidebar-mobile-open');
      });
    }
  }

  // =================================================================
  // 11. DYNAMIC STATUS BAR WIDTHS & CHART BAR HEIGHTS
  // =================================================================
  document.querySelectorAll('.status-bar-seg[data-width]').forEach(function (seg) {
    const widthVal = parseFloat(seg.getAttribute('data-width') || '0');
    if (!isNaN(widthVal) && widthVal >= 0) {
      seg.style.width = widthVal + '%';
    }
  });

  document.querySelectorAll('.dash-chart-bar[data-height]').forEach(function (bar) {
    const heightVal = parseFloat(bar.getAttribute('data-height') || '0');
    if (!isNaN(heightVal) && heightVal >= 0) {
      bar.style.height = heightVal + '%';
    }
  });

  // =================================================================
  // 12. INLINE COLLAPSIBLE FORM PANELS (PROFILE / CUSTOMER / PRODUCT)
  // =================================================================
  document.querySelectorAll('[data-toggle-panel]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      const panelId = btn.getAttribute('data-toggle-panel');
      const panel = panelId ? document.getElementById(panelId) : null;
      if (!panel) return;
      const isHidden = panel.classList.toggle('is-collapsed');
      if (!isHidden) {
        panel.scrollIntoView({ behavior: 'smooth', block: 'start' });
        const firstInput = panel.querySelector('input:not([type="hidden"]), textarea');
        if (firstInput) firstInput.focus();
      }
      if (btn.id === 'btn-edit-profile') {
        btn.textContent = isHidden ? 'Edit Profile' : 'Close Edit Form';
      }
    });
  });

  document.querySelectorAll('[data-close-panel]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      const panelId = btn.getAttribute('data-close-panel');
      const panel = panelId ? document.getElementById(panelId) : null;
      if (panel) panel.classList.add('is-collapsed');
      const editProfileBtn = document.getElementById('btn-edit-profile');
      if (panelId === 'profile-edit-panel' && editProfileBtn) {
        editProfileBtn.textContent = 'Edit Profile';
      }
    });
  });

  // =================================================================
  // 13. ADMIN REGISTRATION FORM VALIDATION
  // =================================================================
  const adminRegForm = document.getElementById('admin-registration-form');
  if (adminRegForm) {
    const aName = document.getElementById('admin_full_name');
    const aEmail = document.getElementById('admin_email');
    const aPhone = document.getElementById('admin_phone');
    const aPass = document.getElementById('admin_password');
    const aConfirm = document.getElementById('admin_confirm_password');

    function valAdminName() {
      const val = aName.value.trim();
      if (!val) return setInlineError(aName, 'error-admin-full-name', 'Full name is required.');
      if (val.length < 2) return setInlineError(aName, 'error-admin-full-name', 'Full name must be at least 2 characters long.');
      if (!/[a-zA-Z]/.test(val)) return setInlineError(aName, 'error-admin-full-name', 'Full name must contain letters.');
      return clearInlineError(aName, 'error-admin-full-name', true);
    }

    function valAdminEmail() {
      const val = aEmail.value.trim();
      if (!val) return setInlineError(aEmail, 'error-admin-email', 'Email address is required.');
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(val)) return setInlineError(aEmail, 'error-admin-email', 'Enter a valid email address.');
      return clearInlineError(aEmail, 'error-admin-email', true);
    }

    function valAdminPhone() {
      const val = aPhone.value.trim();
      const digitsOnly = val.replace(/[\s\-\(\)\+]/g, '');
      if (!val) return setInlineError(aPhone, 'error-admin-phone', 'Phone number is required.');
      if (!/^\d{7,15}$/.test(digitsOnly)) return setInlineError(aPhone, 'error-admin-phone', 'Please enter a valid phone number (7 to 15 digits).');
      return clearInlineError(aPhone, 'error-admin-phone', true);
    }

    function valAdminPass() {
      const val = aPass.value;
      if (!val) return setInlineError(aPass, 'error-admin-password', 'Password is required.');
      if (val.length < 8) return setInlineError(aPass, 'error-admin-password', 'Password must be at least 8 characters long.');
      return clearInlineError(aPass, 'error-admin-password', true);
    }

    function valAdminConfirm() {
      const val = aConfirm.value;
      if (!val) return setInlineError(aConfirm, 'error-admin-confirm-password', 'Please confirm your password.');
      if (val !== aPass.value) return setInlineError(aConfirm, 'error-admin-confirm-password', 'Passwords do not match.');
      return clearInlineError(aConfirm, 'error-admin-confirm-password', true);
    }

    bindValidation([
      [aName, valAdminName],
      [aEmail, valAdminEmail],
      [aPhone, valAdminPhone],
      [aPass, valAdminPass],
      [aConfirm, valAdminConfirm]
    ]);

    adminRegForm.addEventListener('submit', function (e) {
      const ok = valAdminName() & valAdminEmail() & valAdminPhone() & valAdminPass() & valAdminConfirm();
      if (!ok) {
        e.preventDefault();
        const firstInvalid = adminRegForm.querySelector('.form-input.is-invalid');
        if (firstInvalid) firstInvalid.focus();
      }
    });
  }

  // =================================================================
  // 14. DYNAMIC MULTI-PRODUCT INVOICE CALCULATOR & FORMSET ROWS
  // =================================================================
  const invoiceForm = document.getElementById('invoice-create-form');
  const productsDataScript = document.getElementById('invoice-products-data');
  if (invoiceForm && productsDataScript) {
    let productsMap = {};
    try {
      productsMap = JSON.parse(productsDataScript.textContent || '{}');
    } catch (_) {
      productsMap = {};
    }

    const tbody = document.getElementById('invoice-items-tbody');
    const emptyTemplateBody = document.getElementById('empty-invoice-row-template');
    const addRowBtn = document.getElementById('btn-add-invoice-row');
    const totalFormsInput = document.getElementById('id_items-TOTAL_FORMS');

    const subtotalEl = document.getElementById('inv-summary-subtotal');
    const discountEl = document.getElementById('inv-summary-discount');
    const gstEl = document.getElementById('inv-summary-gst');
    const grandEl = document.getElementById('inv-summary-grand');

    function recalculateInvoice() {
      let grossSubtotal = 0;
      let totalDiscount = 0;
      let totalGst = 0;

      tbody.querySelectorAll('.invoice-item-row').forEach(function (row) {
        if (row.classList.contains('is-collapsed')) return;
        const delCheckbox = row.querySelector('input[type="checkbox"][name$="-DELETE"]');
        if (delCheckbox && delCheckbox.checked) return;

        const prodSelect = row.querySelector('.inv-product-select');
        const qtyInput = row.querySelector('.inv-qty-input');
        const gstInput = row.querySelector('.inv-gst-input');
        const discInput = row.querySelector('.inv-discount-input');
        const unitPriceEl = row.querySelector('.inv-unit-price-display');
        const rowTotalEl = row.querySelector('.inv-row-total-display');
        const stockHintEl = row.querySelector('.inv-stock-hint');

        const prodData = prodSelect && prodSelect.value ? productsMap[prodSelect.value] : null;
        const unitPrice = prodData ? parseFloat(prodData.price) : 0;
        const qty = Math.max(0, parseInt((qtyInput && qtyInput.value) || '0', 10) || 0);
        const gstPct = Math.min(100, Math.max(0, parseFloat((gstInput && gstInput.value) || '0') || 0));
        const discPct = Math.min(100, Math.max(0, parseFloat((discInput && discInput.value) || '0') || 0));

        if (unitPriceEl) unitPriceEl.innerHTML = '&#8377;' + unitPrice.toFixed(2);

        if (stockHintEl) {
          if (prodData) {
            stockHintEl.textContent = 'Available stock: ' + prodData.stock + ' ' + prodData.unit;
            stockHintEl.style.color = qty > prodData.stock ? '#DC2626' : '#6B7280';
          } else {
            stockHintEl.textContent = '';
          }
        }

        const base = unitPrice * qty;
        const discAmt = (base * discPct) / 100;
        const taxable = Math.max(0, base - discAmt);
        const gstAmt = (taxable * gstPct) / 100;
        const rowTotal = taxable + gstAmt;

        if (rowTotalEl) rowTotalEl.innerHTML = '&#8377;' + rowTotal.toFixed(2);

        grossSubtotal += base;
        totalDiscount += discAmt;
        totalGst += gstAmt;
      });

      const grandTotal = Math.max(0, grossSubtotal - totalDiscount + totalGst);
      if (subtotalEl) subtotalEl.innerHTML = '&#8377;' + grossSubtotal.toFixed(2);
      if (discountEl) discountEl.innerHTML = '- &#8377;' + totalDiscount.toFixed(2);
      if (gstEl) gstEl.innerHTML = '+ &#8377;' + totalGst.toFixed(2);
      if (grandEl) grandEl.innerHTML = '&#8377;' + grandTotal.toFixed(2);
    }

    function bindRowEvents(row) {
      const prodSelect = row.querySelector('.inv-product-select');
      const qtyInput = row.querySelector('.inv-qty-input');
      const gstInput = row.querySelector('.inv-gst-input');
      const discInput = row.querySelector('.inv-discount-input');
      const removeBtn = row.querySelector('.btn-remove-invoice-row');

      if (prodSelect) {
        prodSelect.addEventListener('change', function () {
          const prodData = prodSelect.value ? productsMap[prodSelect.value] : null;
          if (prodData && gstInput) {
            gstInput.value = prodData.gst_rate;
          }
          if (qtyInput && !qtyInput.value) {
            qtyInput.value = '1';
          }
          recalculateInvoice();
        });
      }

      [qtyInput, gstInput, discInput].forEach(function (inp) {
        if (!inp) return;
        inp.addEventListener('input', recalculateInvoice);
        inp.addEventListener('change', recalculateInvoice);
      });

      if (removeBtn) {
        removeBtn.addEventListener('click', function () {
          const visibleRows = Array.from(tbody.querySelectorAll('.invoice-item-row')).filter(function (r) {
            return !r.classList.contains('is-collapsed');
          });
          if (visibleRows.length <= 1) {
            return;
          }
          const delCheckbox = row.querySelector('input[type="checkbox"][name$="-DELETE"]');
          if (delCheckbox) delCheckbox.checked = true;
          row.classList.add('is-collapsed');
          recalculateInvoice();
        });
      }
    }

    tbody.querySelectorAll('.invoice-item-row').forEach(function (row) {
      const prodSelect = row.querySelector('.inv-product-select');
      const gstInput = row.querySelector('.inv-gst-input');
      if (prodSelect && prodSelect.value && gstInput && !gstInput.value) {
        const prodData = productsMap[prodSelect.value];
        if (prodData) gstInput.value = prodData.gst_rate;
      }
      bindRowEvents(row);
    });

    if (addRowBtn && emptyTemplateBody && totalFormsInput) {
      addRowBtn.addEventListener('click', function () {
        const formIndex = parseInt(totalFormsInput.value || '0', 10);
        const templateRow = emptyTemplateBody.querySelector('.invoice-item-row');
        if (!templateRow) return;

        const newRow = templateRow.cloneNode(true);
        newRow.innerHTML = newRow.innerHTML.replace(/__prefix__/g, String(formIndex));
        totalFormsInput.value = String(formIndex + 1);

        tbody.appendChild(newRow);
        bindRowEvents(newRow);
        recalculateInvoice();
      });
    }

    recalculateInvoice();
  }

  // =================================================================
  // 15. INVOICE QR PREVIEW MODAL
  // =================================================================
  const qrModal = document.getElementById('qr-preview-modal');
  if (qrModal) {
    const qrImg = document.getElementById('qr-modal-img');
    const qrInv = document.getElementById('qr-modal-inv');
    const qrCust = document.getElementById('qr-modal-customer');
    const qrSum = document.getElementById('qr-modal-summary');
    const qrTotal = document.getElementById('qr-modal-total');

    function closeQrModal() {
      qrModal.classList.remove('is-open');
      qrModal.setAttribute('aria-hidden', 'true');
    }

    document.querySelectorAll('[data-open-qr]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        if (qrImg) qrImg.setAttribute('src', btn.getAttribute('data-qr-src') || '');
        if (qrInv) qrInv.textContent = btn.getAttribute('data-inv-number') || '';
        if (qrCust) qrCust.textContent = 'Customer: ' + (btn.getAttribute('data-inv-customer') || '');
        if (qrSum) qrSum.textContent = btn.getAttribute('data-inv-summary') || '';
        if (qrTotal) qrTotal.textContent = 'Total: ' + (btn.getAttribute('data-inv-total') || '');
        qrModal.classList.add('is-open');
        qrModal.setAttribute('aria-hidden', 'false');
      });
    });

    qrModal.querySelectorAll('[data-close-qr-modal]').forEach(function (btn) {
      btn.addEventListener('click', closeQrModal);
    });

    qrModal.addEventListener('click', function (e) {
      if (e.target === qrModal) closeQrModal();
    });

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && qrModal.classList.contains('is-open')) {
        closeQrModal();
      }
    });
  }

  // =================================================================
  // 16. DATE-RANGE REPORT CLIENT-SIDE VALIDATION
  // =================================================================
  document.querySelectorAll('.date-range-report-form').forEach(function (repForm) {
    repForm.addEventListener('submit', function (e) {
      const startInput = repForm.querySelector('#report_start_date');
      const endInput = repForm.querySelector('#report_end_date');
      const errBox = repForm.querySelector('#error-date-range');
      if (!startInput || !endInput) return;

      const sVal = startInput.value.trim();
      const eVal = endInput.value.trim();
      let msg = '';

      if (!sVal || !eVal) {
        msg = 'Please select both start date and end date.';
      } else if (sVal > eVal) {
        msg = 'Invalid date range: End date must be on or after start date.';
      }

      if (msg) {
        e.preventDefault();
        startInput.classList.toggle('is-invalid', !sVal || sVal > eVal);
        endInput.classList.toggle('is-invalid', !eVal || sVal > eVal);
        if (errBox) {
          const span = errBox.querySelector('span');
          if (span) span.textContent = msg;
          else errBox.textContent = msg;
          errBox.classList.add('visible');
        }
      }
    });
  });

});
