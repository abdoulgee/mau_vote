"use client";

import type { FieldOut } from "@/lib/api";

import { Field, Input, Select, Textarea } from "./ui";

export type Answers = Record<string, string | string[]>;

/** Renders the ELCOM-configured fields (registration and open-mode check-in). */
export function FormFields({
  fields,
  answers,
  errors,
  onChange,
}: {
  fields: FieldOut[];
  answers: Answers;
  errors: Record<string, string>;
  onChange: (key: string, value: string | string[]) => void;
}) {
  return (
    <div className="space-y-5">
      {fields.map((field) => {
        const id = `field-${field.field_key}`;
        const value = answers[field.field_key] ?? (field.field_type === "CHECKBOX" ? [] : "");
        const label = field.required ? field.label : `${field.label} (optional)`;
        const common = {
          id,
          name: field.field_key,
          "aria-invalid": Boolean(errors[field.field_key]) || undefined,
        };
        let input: React.ReactNode;
        switch (field.field_type) {
          case "TEXTAREA":
            input = (
              <Textarea {...common} rows={4} placeholder={field.placeholder ?? undefined} value={value as string} onChange={(e) => onChange(field.field_key, e.target.value)} />
            );
            break;
          case "DROPDOWN":
            input = (
              <Select {...common} className="w-full" value={value as string} onChange={(e) => onChange(field.field_key, e.target.value)}>
                <option value="">Choose…</option>
                {field.options.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </Select>
            );
            break;
          case "RADIO":
          case "CHECKBOX": {
            const multiple = field.field_type === "CHECKBOX";
            input = (
              <div className="space-y-2" role={multiple ? "group" : "radiogroup"} aria-labelledby={`${id}-label`}>
                {field.options.map((o) => {
                  const checked = multiple ? (value as string[]).includes(o.value) : value === o.value;
                  return (
                    <label key={o.value} className="flex items-center gap-2 text-sm text-neutral-800">
                      <input
                        type={multiple ? "checkbox" : "radio"}
                        name={field.field_key}
                        className="size-4 accent-brand-700"
                        checked={checked}
                        onChange={(e) => {
                          if (!multiple) onChange(field.field_key, o.value);
                          else {
                            const current = value as string[];
                            onChange(field.field_key, e.target.checked ? [...current, o.value] : current.filter((v) => v !== o.value));
                          }
                        }}
                      />
                      {o.label}
                    </label>
                  );
                })}
              </div>
            );
            break;
          }
          default:
            input = (
              <Input
                {...common}
                type={field.field_type === "EMAIL" ? "email" : field.field_type === "PHONE" ? "tel" : field.field_type === "NUMBER" ? "number" : "text"}
                inputMode={field.field_type === "PHONE" ? "tel" : field.field_type === "NUMBER" ? "decimal" : undefined}
                autoCapitalize={field.system_role === "MATRIC" ? "characters" : undefined}
                autoComplete={field.system_role === "FULL_NAME" ? "name" : field.field_type === "EMAIL" ? "email" : field.field_type === "PHONE" ? "tel" : "off"}
                placeholder={field.placeholder ?? undefined}
                value={value as string}
                onChange={(e) => onChange(field.field_key, e.target.value)}
              />
            );
        }
        return (
          <div key={field.field_key}>
            <span id={`${id}-label`} className="sr-only">
              {label}
            </span>
            <Field label={label} htmlFor={id} hint={field.help_text} error={errors[field.field_key]}>
              {input}
            </Field>
          </div>
        );
      })}
    </div>
  );
}

/** Drop empty optional answers before sending. */
export function cleanAnswers(answers: Answers): Answers {
  return Object.fromEntries(
    Object.entries(answers).filter(([, v]) => (Array.isArray(v) ? v.length > 0 : v.trim() !== "")),
  );
}
