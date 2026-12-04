// Email validation pattern
const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;


/* ---------------- SIGNUP FORM ---------------- */

const signupForm = document.getElementById("signupForm");

if (signupForm) {

    const fullNameInput = document.getElementById("fullName");
    const companyInput = document.getElementById("company");
    const emailInput = document.getElementById("email");
    const passwordInput = document.getElementById("password");
    const confirmPasswordInput = document.getElementById("confirmPassword");
    const termsCheckbox = document.getElementById("terms");

    const fullNameError = document.getElementById("fullNameError");
    const companyError = document.getElementById("companyError");
    const emailError = document.getElementById("emailError");
    const passwordError = document.getElementById("passwordError");
    const confirmPasswordError = document.getElementById("confirmPasswordError");
    const termsError = document.getElementById("termsError");


    signupForm.addEventListener("submit", function (event) {

        let isValid = true;

        /* ---- Full Name ---- */

        const fullName = fullNameInput.value.trim();

        if (fullName === "") {
            fullNameError.textContent = "Please enter your full name.";
            isValid = false;

        } else if (fullName.length < 3) {
            fullNameError.textContent = "Name must contain at least 3 characters.";
            isValid = false;

        } else if (!/^[\p{L}\p{M}]+(?:[ '\u2019-][\p{L}\p{M}]+)*$/u.test(fullName)) {
            fullNameError.textContent = "Please enter a valid name using letters.";
            isValid = false;

        } else {
            fullNameError.textContent = "";
        }


        /* ---- Company Name ---- */

        const company = companyInput.value.trim();

        if (company === "") {
            companyError.textContent = "Please enter your business or company name.";
            isValid = false;

        } else {
            companyError.textContent = "";
        }


        /* ---- Email ---- */

        const email = emailInput.value.trim();

        if (email === "") {
            emailError.textContent = "Please enter your email address.";
            isValid = false;

        } else if (!emailPattern.test(email)) {
            emailError.textContent = "Please enter a valid email address.";
            isValid = false;

        } else {
            emailError.textContent = "";
        }


        /* ---- Password ---- */

        const password = passwordInput.value;

        if (password === "") {
            passwordError.textContent = "Please enter a password.";
            isValid = false;

        } else if (password.length < 8) {
            passwordError.textContent = "Password must contain at least 8 characters.";
            isValid = false;

        } else {
            passwordError.textContent = "";
        }


        /* ---- Confirm Password ---- */

        const confirmPassword = confirmPasswordInput.value;

        if (confirmPassword === "") {
            confirmPasswordError.textContent = "Please confirm your password.";
            isValid = false;

        } else if (confirmPassword !== password) {
            confirmPasswordError.textContent = "Passwords do not match.";
            isValid = false;

        } else {
            confirmPasswordError.textContent = "";
        }


        /* ---- Terms & Conditions ---- */

        if (!termsCheckbox.checked) {
            termsError.textContent = "Please accept the Terms & Conditions.";
            isValid = false;

        } else {
            termsError.textContent = "";
        }


        /* ---- Final Result ---- */

        if (!isValid) {
            event.preventDefault();
        }

        // If valid, the form submits normally to Django.
    });


    /* ---- Clear Errors While Typing ---- */

    fullNameInput.addEventListener("input", function () {
        fullNameError.textContent = "";
    });

    companyInput.addEventListener("input", function () {
        companyError.textContent = "";
    });

    emailInput.addEventListener("input", function () {
        emailError.textContent = "";
    });

    passwordInput.addEventListener("input", function () {
        passwordError.textContent = "";
    });

    confirmPasswordInput.addEventListener("input", function () {
        confirmPasswordError.textContent = "";
    });

    termsCheckbox.addEventListener("change", function () {
        termsError.textContent = "";
    });

}


/* ---------------- LOGIN FORM ---------------- */

const loginForm = document.getElementById("loginForm");

if (loginForm) {

    const loginEmailInput = document.getElementById("loginEmail");
    const loginPasswordInput = document.getElementById("loginPassword");

    const loginEmailError = document.getElementById("loginEmailError");
    const loginPasswordError = document.getElementById("loginPasswordError");


    loginForm.addEventListener("submit", function (event) {

        let isValid = true;

        /* ---- Email ---- */

        const email = loginEmailInput.value.trim();

        if (email === "") {
            loginEmailError.textContent = "Please enter your email address.";
            isValid = false;

        } else if (!emailPattern.test(email)) {
            loginEmailError.textContent = "Please enter a valid email address.";
            isValid = false;

        } else {
            loginEmailError.textContent = "";
        }


        /* ---- Password ---- */

        const password = loginPasswordInput.value;

        if (password === "") {
            loginPasswordError.textContent = "Please enter your password.";
            isValid = false;

        } else if (password.length < 8) {
            loginPasswordError.textContent = "Password must contain at least 8 characters.";
            isValid = false;

        } else {
            loginPasswordError.textContent = "";
        }


        /* ---- Final Result ---- */

        if (!isValid) {
            event.preventDefault();
        }

        // If valid, the form submits normally to Django.
    });


    /* ---- Clear Errors While Typing ---- */

    loginEmailInput.addEventListener("input", function () {
        loginEmailError.textContent = "";
    });

    loginPasswordInput.addEventListener("input", function () {
        loginPasswordError.textContent = "";
    });

}
