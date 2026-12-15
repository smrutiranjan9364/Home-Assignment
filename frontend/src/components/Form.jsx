import { useEffect, useRef, useState } from "react";

export const FIELD_NAMES = { file: "a CSV file" };
export function fieldLabel(control) {
  const label = control.closest("label");
  const text = label?.querySelector(".label-text")?.textContent || "";
  return text.replace("*", "").trim() || control.name || "This field";
}
export function fieldMessage(control) {
  const v = control.validity,
    name = fieldLabel(control);
  if (v.valueMissing)
    return control.tagName === "SELECT"
      ? `Select ${name.toLowerCase()}`
      : control.type === "file"
        ? "Choose a CSV file"
        : `${name} is required`;
  if (v.typeMismatch)
    return control.type === "email"
      ? "Enter a valid email address"
      : `${name} is not valid`;
  if (v.tooShort)
    return `${name} must be at least ${control.minLength} characters`;
  if (v.tooLong)
    return `${name} must be at most ${control.maxLength} characters`;
  if (v.patternMismatch) return `${name} has an invalid format`;
  return control.validationMessage;
}
export function clearField(control) {
  control.removeAttribute("aria-invalid");
  control.closest("label")?.removeAttribute("data-error");
}
/* Form with inline field validation: no browser bubbles, red messages under each field. */
export function Form({ onSubmit, children, ...props }) {
  const ref = useRef();
  const [hasRequired, setHasRequired] = useState(false);
  useEffect(() => {
    setHasRequired(!!ref.current?.querySelector(".req"));
  });
  function validate(e) {
    const form = ref.current;
    let first = null;
    for (const control of form.elements) {
      if (!control.willValidate) continue;
      if (
        control.required &&
        control.type !== "file" &&
        control.type !== "checkbox" &&
        control.tagName !== "SELECT" &&
        !control.value.trim()
      )
        control.setCustomValidity(" ");
      else control.setCustomValidity("");
      if (control.checkValidity()) {
        clearField(control);
        continue;
      }
      first ||= control;
      const message = control.validity.customError
        ? `${fieldLabel(control)} is required`
        : fieldMessage(control);
      control.setAttribute("aria-invalid", "true");
      const label = control.closest("label");
      if (label) label.setAttribute("data-error", message);
    }
    if (first) {
      e.preventDefault();
      first.focus();
      if (!first.closest("label")) first.reportValidity();
      return false;
    }
    return true;
  }
  return (
    <form
      {...props}
      ref={ref}
      noValidate
      onInput={(e) => {
        e.target.setCustomValidity?.("");
        clearField(e.target);
      }}
      onChange={(e) => clearField(e.target)}
      onSubmit={(e) => {
        if (validate(e)) onSubmit?.(e);
        else e.preventDefault();
      }}
    >
      {hasRequired && (
        <p className="required-note">
          <i className="req" aria-hidden="true">
            *
          </i>{" "}
          Required field
        </p>
      )}
      {children}
    </form>
  );
}
