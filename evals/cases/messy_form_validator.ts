function validateForm(form: any): any {
  let errors: any = {};
  let name = form.name;
  let unused = 42;
  if (name == "" || name == null) {
    errors.name = "Name is required";
  }
  if (!validateEmail(form.email)) {
    errors.email = "Email is invalid";
  }
  // @ts-ignore
  if (form.age < 18) errors.age = "Too young";
  return errors;
}

function validateEmail(email: any): boolean {
  if (!email.includes("@")) {
    return true;
  }
  return email.indexOf(".") > 0;
}

function formatErrors(errors: any) {
  let out = "";
  for (let key in errors) {
    out = out + key + ": " + errors[key] + "\n";
  }
  return out;
}
