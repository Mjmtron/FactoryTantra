/** shadcn/ui-pattern components (cva + tailwind-merge + Radix), written in-repo so the build needs no registry access. */
import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { cva, type VariantProps } from "class-variance-authority";
import { X, Loader2, AlertTriangle, CheckCircle2, Info } from "lucide-react";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md text-sm font-medium transition-colors disabled:pointer-events-none disabled:opacity-50",
  { variants: {
      variant: { default: "bg-primary text-primary-foreground hover:bg-primary/90", secondary: "bg-secondary text-secondary-foreground hover:bg-secondary/80",
        outline: "border border-input bg-transparent hover:bg-accent hover:text-accent-foreground", ghost: "hover:bg-accent hover:text-accent-foreground",
        destructive: "bg-destructive text-destructive-foreground hover:bg-destructive/90" },
      size: { default: "h-9 px-4 py-2", sm: "h-8 px-3 text-xs", lg: "h-11 px-6", icon: "h-9 w-9" } },
    defaultVariants: { variant: "default", size: "default" } },
);
export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> { asChild?: boolean; loading?: boolean }
export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(({ className, variant, size, asChild, loading, children, disabled, ...p }, ref) => {
  // Radix Slot needs exactly one child element, so the spinner is only added for a real <button>.
  if (asChild) return <Slot ref={ref as any} className={cn(buttonVariants({ variant, size }), className)} {...p}>{children as React.ReactElement}</Slot>;
  return <button ref={ref} className={cn(buttonVariants({ variant, size }), className)} disabled={disabled || loading} {...p}>{loading && <Loader2 className="h-4 w-4 animate-spin" />}{children}</button>;
});
Button.displayName = "Button";

export const Card = ({ className, ...p }: React.HTMLAttributes<HTMLDivElement>) => <div className={cn("rounded-lg border bg-card text-card-foreground shadow-sm", className)} {...p} />;
export const CardHeader = ({ className, ...p }: React.HTMLAttributes<HTMLDivElement>) => <div className={cn("flex items-center justify-between gap-2 p-4 pb-2", className)} {...p} />;
export const CardTitle = ({ className, ...p }: React.HTMLAttributes<HTMLHeadingElement>) => <h3 className={cn("text-sm font-semibold tracking-wide text-muted-foreground uppercase", className)} {...p} />;
export const CardContent = ({ className, ...p }: React.HTMLAttributes<HTMLDivElement>) => <div className={cn("p-4 pt-2", className)} {...p} />;

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(({ className, ...p }, ref) =>
  <input ref={ref} className={cn("flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm placeholder:text-muted-foreground disabled:opacity-50", className)} {...p} />);
Input.displayName = "Input";
export const Textarea = ({ className, ...p }: React.TextareaHTMLAttributes<HTMLTextAreaElement>) =>
  <textarea className={cn("flex min-h-[72px] w-full rounded-md border border-input bg-background px-3 py-2 text-sm", className)} {...p} />;
export const Select = ({ className, ...p }: React.SelectHTMLAttributes<HTMLSelectElement>) =>
  <select className={cn("h-9 rounded-md border border-input bg-background px-2 text-sm", className)} {...p} />;
export const Label = ({ className, ...p }: React.LabelHTMLAttributes<HTMLLabelElement>) => <label className={cn("text-xs font-medium text-muted-foreground", className)} {...p} />;
/** Labelled form field: the label is programmatically tied to its control (screen readers, click-to-focus, test selectors). */
export function Field({ label, children, hint }: { label: string; children: React.ReactElement; hint?: string }) {
  const id = React.useId();
  const control = React.isValidElement(children) ? React.cloneElement(children as React.ReactElement<any>, { id: (children as any).props.id ?? id, "aria-describedby": hint ? id + "-hint" : undefined }) : children;
  return <div className="space-y-1"><Label htmlFor={(children as any)?.props?.id ?? id}>{label}</Label>{control}{hint && <p id={id + "-hint"} className="text-xs text-muted-foreground">{hint}</p>}</div>;
}

const badgeVariants = cva("inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium", {
  variants: { tone: { neutral: "bg-muted text-muted-foreground", good: "border-success/40 bg-success/10 text-success", warn: "border-warning/40 bg-warning/10 text-warning",
    bad: "border-destructive/40 bg-destructive/10 text-destructive", info: "border-primary/40 bg-primary/10 text-primary" } }, defaultVariants: { tone: "neutral" } });
export const Badge = ({ className, tone, ...p }: React.HTMLAttributes<HTMLSpanElement> & VariantProps<typeof badgeVariants>) => <span className={cn(badgeVariants({ tone }), className)} {...p} />;

export const Spinner = ({ label = "Loading…" }: { label?: string }) => <div role="status" className="flex items-center gap-2 p-6 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" />{label}</div>;

export function Notice({ kind = "info", title, children }: { kind?: "info" | "error" | "success" | "warning"; title?: string; children?: React.ReactNode }) {
  const map = { info: ["border-primary/40 bg-primary/5", Info], error: ["border-destructive/50 bg-destructive/10", AlertTriangle],
    success: ["border-success/40 bg-success/10", CheckCircle2], warning: ["border-warning/50 bg-warning/10", AlertTriangle] } as const;
  const [cls, Icon] = map[kind];
  return <div role={kind === "error" ? "alert" : "status"} className={cn("flex gap-3 rounded-md border p-3 text-sm", cls)}><Icon className="mt-0.5 h-4 w-4 shrink-0" /><div>{title && <p className="font-medium">{title}</p>}<div className="text-muted-foreground">{children}</div></div></div>;
}

export const Dialog = DialogPrimitive.Root;
export function DialogContent({ title, description, children, className }: { title: string; description?: string; children: React.ReactNode; className?: string }) {
  return (
    <DialogPrimitive.Portal>
      <DialogPrimitive.Overlay className="fixed inset-0 z-40 bg-black/60" />
      <DialogPrimitive.Content className={cn("fixed left-1/2 top-1/2 z-50 max-h-[90vh] w-[min(92vw,640px)] -translate-x-1/2 -translate-y-1/2 overflow-auto rounded-lg border bg-card p-5 shadow-xl", className)}>
        <div className="mb-3 flex items-start justify-between gap-4">
          <div><DialogPrimitive.Title className="text-lg font-semibold">{title}</DialogPrimitive.Title>
            <DialogPrimitive.Description className="text-sm text-muted-foreground">{description || " "}</DialogPrimitive.Description></div>
          <DialogPrimitive.Close className="rounded p-1 hover:bg-accent" aria-label="Close"><X className="h-4 w-4" /></DialogPrimitive.Close>
        </div>
        {children}
      </DialogPrimitive.Content>
    </DialogPrimitive.Portal>
  );
}

export function Tabs({ tabs, value, onChange }: { tabs: { id: string; label: string }[]; value: string; onChange: (id: string) => void }) {
  return (
    <div role="tablist" className="flex flex-wrap gap-1 border-b">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)}
          className={cn("-mb-px border-b-2 px-3 py-2 text-sm font-medium", value === t.id ? "border-primary text-foreground" : "border-transparent text-muted-foreground hover:text-foreground")}>{t.label}</button>
      ))}
    </div>
  );
}
