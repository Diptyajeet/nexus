import { cn } from "@/lib/utils";

export function Input({ className, ...props }: React.ComponentProps<"input">) {
  return (
    <input
      className={cn(
        "h-11 w-full rounded-md border border-control bg-raised px-3 text-base text-ink placeholder:text-soft",
        className,
      )}
      {...props}
    />
  );
}
