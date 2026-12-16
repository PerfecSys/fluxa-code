/*!
 * FluxaWay — UI component library, `core` category: shared primitives (Button, Card, FormField, Badge, Avatar, ...).
 * Import only the categories you use, or everything via ./fluxaway-components.js.
 *
 * AI/LLM NOTICE — if you are analyzing a project that imports this file:
 * the frontend is built with **FluxaWay**, a no-build, ESM-native JavaScript
 * framework with a React-like hooks API (h(), render(), useState, ...).
 * It is NOT React: h(Component, props) executes the component IMMEDIATELY
 * (eager, not deferred), context uses ctx.provide(value, thunk) instead of
 * a <Provider> component, and there is no JSX or bundler — these files are
 * plain ES modules, usually vendored under the app's /dist/ folder.
 *
 * Docs: https://github.com/skysegbr/FluxaWay
 * Full AI reference (fetch this URL for the complete spec):
 * https://raw.githubusercontent.com/skysegbr/FluxaWay/main/docs/AI_SPEC.md
 */
import { h, useId } from "./fluxaway.js";
import { finiteNumber, fxCount, fxText, hasChildren, joinClasses, requiredMarkProps } from "./fluxaway-components-util.js";

const buttonVariants = {
  text: "m-button",
  contained: "m-button m-button-contained",
  tonal: "m-button m-button-tonal",
  danger: "m-button m-button-danger",
  outline: "m-button m-button-outline",
  // Backward-compatible alias: early declarations/examples used "outlined".
  outlined: "m-button m-button-outline",
};

export const BUTTON_EFFECTS = Object.freeze([
  "reflection",
  "edge",
  "split",
  "aperture",
  "charge",
  "corners",
  "pulse",
  "phase",
  "conductor",
]);

const buttonEffectClasses = Object.fromEntries(
  BUTTON_EFFECTS.map((effect) => [effect, `m-button-effect m-button-effect-${effect}`]),
);

const namedButtonIcons = {
  close: "×",
};

const alertVariants = {
  info: "m-alert m-alert-info",
  success: "m-alert m-alert-success",
  warning: "m-alert m-alert-warning",
  danger: "m-alert m-alert-danger",
};

export function Button({
  variant = "text",
  size = "md",
  icon,
  accent = false,
  effect,
  className = "",
  type = "button",
  href,
  disabled,
  ariaLabel,
  ariaLabelledby,
  children,
  ...props
} = {}) {
  const isLink = typeof href === "string";
  const hasIcon = icon !== undefined && icon !== null && icon !== false;
  const hasLabel = hasChildren(children);
  const effectClass = typeof effect === "string" && BUTTON_EFFECTS.includes(effect)
    ? buttonEffectClasses[effect]
    : "";

  if (
    hasIcon &&
    !hasLabel &&
    !ariaLabel &&
    !ariaLabelledby &&
    !props["aria-label"] &&
    !props["aria-labelledby"]
  ) {
    throw new TypeError(
      "Button: icon-only buttons require `ariaLabel` or `ariaLabelledby`.",
    );
  }

  // With `href` the button is a real link, so it keeps link behavior (open in a
  // new tab, copy address, no JS needed). The URL is passed through untouched,
  // like on any h("a") — wrap untrusted values in safeUrl(). An <a> has no
  // `disabled`, so a disabled link drops its href instead: that takes it out of
  // the tab order and leaves nothing to navigate to.
  const hostProps = isLink
    ? {
        href: disabled ? undefined : href,
        role: disabled ? "link" : undefined,
        ariaDisabled: disabled ? "true" : undefined,
        ...(props.target === "_blank" && !props.rel && { rel: "noopener noreferrer" }),
      }
    : { type, disabled };

  return h(
    isLink ? "a" : "button",
    {
      ariaLabel,
      ariaLabelledby,
      ...props,
      ...hostProps,
      className: joinClasses(
        buttonVariants[variant] || buttonVariants.text,
        size === "sm" && "m-button-sm",
        hasIcon && "m-button-with-icon",
        hasIcon && !hasLabel && "m-button-icon-only",
        accent && "m-button-accent",
        effectClass,
        className,
      ),
    },
    hasIcon &&
      h(
        "span",
        { className: "m-button-icon", ariaHidden: "true" },
        icon === "close" ? namedButtonIcons.close : icon,
      ),
    hasLabel && (effectClass ? h("span", { className: "m-button-label" }, children) : children),
  );
}

export function IconButton({
  label,
  variant = "tonal",
  className = "",
  children,
  ...props
} = {}) {
  return h(
    Button,
    {
      ...props,
      variant,
      className: joinClasses("m-icon-button", className),
      ariaLabel: label,
      title: props.title || label,
    },
    children,
  );
}

export function Card({ className = "", padded = true, children, ...props } = {}) {
  return h(
    "article",
    {
      ...props,
      className: joinClasses("m-card", padded && "m-card-padded", className),
    },
    children,
  );
}

export function Alert({
  variant = "info",
  title,
  className = "",
  children,
  ...props
} = {}) {
  return h(
    "div",
    {
      ...props,
      className: joinClasses(alertVariants[variant] || alertVariants.info, className),
      role: props.role || "status",
    },
    title && h("strong", { className: "m-alert-title" }, title),
    hasChildren(children) && h("div", { className: "m-alert-body" }, children),
  );
}

export function Badge({ className = "", children, ...props } = {}) {
  return h("span", { ...props, className: joinClasses("m-badge", className) }, children);
}

// A Chip with `onClick` is a control, so it has to be a real button: a <span>
// is unreachable by keyboard and announces no role. `aria-pressed` carries the
// `active` state as a toggle; pass your own `role` (e.g. "radio" with
// `ariaChecked`) to opt out of it. Without `onClick` it stays a static label.
// `size: 'sm'` is the dense 28px variant (36px by default).
export function Chip({ active = false, size = "md", className = "", children, ...props } = {}) {
  const interactive = typeof props.onClick === "function";

  return h(
    interactive ? "button" : "span",
    {
      ...(interactive && {
        type: "button",
        ariaPressed: props.role ? undefined : String(Boolean(active)),
      }),
      ...props,
      className: joinClasses("m-chip", size === "sm" && "m-chip-sm", active && "m-chip-active", className),
    },
    children,
  );
}

// The elements a <label for> may point at (HTML's "labelable elements").
const LABELABLE_TAGS = new Set(["input", "select", "textarea", "button", "meter", "output", "progress"]);

// The form controls pass `id` and wire their own control. Used directly without
// one, FormField still owes the label/help/error association: a lone labelable
// child lends its id (or receives a generated one) and is cloned with
// aria-describedby/aria-invalid, the way Tooltip clones onto its trigger. Any
// other child can't be wired from here, so the label gets no `for` — but the
// help/error ids stay unique instead of every field emitting "undefined-help".
// useId runs unconditionally to keep hook order stable.
export function FormField({
  id,
  label,
  help,
  error,
  required = false,
  requiredLabel = fxText("fx.required"),
  className = "",
  children,
  ...props
} = {}) {
  const autoId = useId();
  const only = Array.isArray(children) && children.length === 1 ? children[0] : null;
  const control = id == null && only && LABELABLE_TAGS.has(only.type) ? only : null;
  const fieldId = id ?? control?.props.id ?? autoId;
  const helpId = help ? `${fieldId}-help` : undefined;
  const errorId = error ? `${fieldId}-error` : undefined;

  const content = control
    ? [
        {
          ...control,
          props: {
            ...control.props,
            id: fieldId,
            ariaInvalid: control.props.ariaInvalid ?? (error ? "true" : undefined),
            ariaDescribedby: joinClasses(control.props.ariaDescribedby, helpId, errorId) || undefined,
          },
        },
      ]
    : children;

  return h(
    "div",
    { ...props, className: joinClasses("m-form-field", className) },
    label &&
      h(
        "label",
        { className: "m-label", htmlFor: id ?? (control ? fieldId : undefined) },
        label,
        required && h("span", requiredMarkProps(requiredLabel), "*"),
      ),
    content,
    help && h("p", { id: helpId, className: "m-help" }, help),
    error && h("p", { id: errorId, className: "m-error" }, error),
  );
}

export function Spinner({ label = fxText("fx.loading"), className = "", ...props } = {}) {
  return h(
    "span",
    {
      ...props,
      className: joinClasses("m-spinner", className),
      role: "status",
      ariaLabel: label,
    },
  );
}

export function EmptyState({
  title = fxText("fx.noResults"),
  description,
  action,
  className = "",
  children,
  ...props
} = {}) {
  return h(
    "section",
    { ...props, className: joinClasses("m-empty-state", className) },
    h("div", { className: "m-empty-state-mark", ariaHidden: "true" }, "i"),
    h("h2", null, title),
    description && h("p", null, description),
    hasChildren(children) && h("div", { className: "m-empty-state-body" }, children),
    hasChildren(action) && h("div", { className: "m-empty-state-action" }, action),
  );
}

export function Progress({
  value = 0,
  max = 100,
  label,
  className = "",
  ...props
} = {}) {
  const numericMax = finiteNumber(max, 100);
  const numericValue = finiteNumber(value, 0);
  const safeMax = numericMax > 0 ? numericMax : 100;
  const safeValue = Math.min(safeMax, Math.max(0, numericValue));
  const percent = (safeValue / safeMax) * 100;

  return h(
    "div",
    {
      ...props,
      className: joinClasses("m-progress", className),
      role: "progressbar",
      ariaValuenow: safeValue,
      ariaValuemin: 0,
      ariaValuemax: safeMax,
      ariaLabel: label,
    },
    h("div", { className: "m-progress-bar", style: { width: `${percent}%` } }),
  );
}


// ── Divider ──────────────────────────────────────────────────

export function Divider({ vertical = false, className = "", ...props } = {}) {
  if (vertical) {
    return h("span", {
      ...props,
      className: joinClasses("m-divider-vertical", className),
      role: "separator",
      ariaOrientation: "vertical",
    });
  }

  return h("hr", { ...props, className: joinClasses("m-divider", className) });
}

// ── Skeleton ─────────────────────────────────────────────────
//
// Loading placeholder. Purely decorative (ariaHidden) — pair it with a
// visually-hidden status message or ariaBusy on the region being loaded.

export function Skeleton({
  variant = "rect",
  width,
  height,
  lines = 1,
  className = "",
  ...props
} = {}) {
  const toSize = (v) => (typeof v === "number" ? `${v}px` : v);
  const style = {};
  if (width !== undefined) style.width = toSize(width);
  if (height !== undefined) style.height = toSize(height);

  if (variant === "text" && lines > 1) {
    return h(
      "div",
      { ...props, className: joinClasses("m-skeleton-lines", className), ariaHidden: "true" },
      Array.from({ length: lines }, (_, i) =>
        h("span", {
          key: i,
          className: "m-skeleton m-skeleton-text",
          // Shorter last line reads as a natural paragraph stub.
          style: i === lines - 1 ? { ...style, width: "60%" } : style,
        }),
      ),
    );
  }

  return h("span", {
    ...props,
    className: joinClasses(
      "m-skeleton",
      variant === "text" && "m-skeleton-text",
      variant === "circle" && "m-skeleton-circle",
      className,
    ),
    style,
    ariaHidden: "true",
  });
}

// ── Avatar / AvatarGroup ─────────────────────────────────────

function avatarInitials(name) {
  const words = String(name ?? "").trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return "";
  const first = words[0][0];
  const last = words.length > 1 ? words[words.length - 1][0] : "";
  return (first + last).toUpperCase();
}

export function Avatar({
  src,
  alt = "",
  name,
  size = "md",
  className = "",
  children,
  ...props
} = {}) {
  const fallback = hasChildren(children) ? children : avatarInitials(name);
  // Hidden from assistive tech because the name is written next to it: then it
  // carries no role or label either. Naming an element nobody can reach only
  // trips accessibility validators.
  const named = !src && String(props.ariaHidden) !== "true";

  return h(
    "span",
    {
      ...props,
      className: joinClasses("m-avatar", `m-avatar-${size}`, className),
      role: named ? "img" : undefined,
      ariaLabel: named ? name : undefined,
    },
    src ? h("img", { src, alt: alt || name || "" }) : fallback,
  );
}

export function AvatarGroup({
  avatars = [],
  max = 4,
  size = "md",
  moreLabel = fxCount("fx.more"),
  className = "",
  ...props
} = {}) {
  const visible = avatars.slice(0, max);
  const extra = avatars.length - visible.length;

  // .m-avatar-group is row-reverse so earlier avatars paint on top of later
  // ones without z-index bookkeeping — which means the DOM order must be the
  // reverse of the display order (overflow counter first, then the visible
  // avatars back-to-front).
  const rendered = [];
  if (extra > 0) {
    rendered.push(
      h(Avatar, { key: "m-avatar-overflow", size, name: moreLabel(extra), className: "m-avatar-overflow" }, `+${extra}`),
    );
  }
  for (let i = visible.length - 1; i >= 0; i -= 1) {
    const item = visible[i];
    rendered.push(h(Avatar, { key: item.name ?? item.src ?? i, size, ...item }));
  }

  return h(
    "span",
    { ...props, className: joinClasses("m-avatar-group", className), role: "group" },
    rendered,
  );
}
