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

    // 1. Full Name Validation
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
      if (!/[a-zA-Z]/.test(val)) {
        setFieldError(fullNameInput, 'error-reg-full-name', 'Full name must contain letters.');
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

    // 3. Phone Validation
    function validatePhone() {
      const val = phoneInput.value.trim();
      // Accepts phone formats with digits, optional +, dashes, spaces (7-15 digits)
      const digitsOnly = val.replace(/[\s\-\(\)\+]/g, '');
      if (!val) {
        setFieldError(phoneInput, 'error-reg-phone', 'Phone number is required.');
        return false;
      }
      if (!/^\d{7,15}$/.test(digitsOnly)) {
        setFieldError(phoneInput, 'error-reg-phone', 'Please enter a valid phone number (7 to 15 digits).');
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

    // Event Listeners for Live Feedback
    fullNameInput.addEventListener('blur', validateFullName);
    fullNameInput.addEventListener('input', function () {
      if (fullNameInput.classList.contains('is-invalid')) validateFullName();
    });

    emailInput.addEventListener('blur', validateEmail);
    emailInput.addEventListener('input', function () {
      if (emailInput.classList.contains('is-invalid')) validateEmail();
    });

    phoneInput.addEventListener('blur', validatePhone);
    phoneInput.addEventListener('input', function () {
      if (phoneInput.classList.contains('is-invalid')) validatePhone();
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

});
