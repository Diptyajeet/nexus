import { cva, type VariantProps } from "class-variance-authority";
import { Slot } from "radix-ui";
import { cn } from "@/lib/utils";

const styles = cva(
  "inline-flex shrink-0 items-center justify-center gap-2 rounded-md font-medium whitespace-nowrap transition-colors disabled:cursor-not-allowed disabled:opacity-55 [&_svg]:size-4 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        solid: "bg-ink text-sheet hover:bg-ink/85",
        outline: "border border-control bg-transparent text-ink hover:bg-ink/6",
        ghost: "text-soft hover:bg-ink/8 hover:text-ink",
        danger: "border border-bad text-bad hover:bg-bad/10",
      },
      size: { md: "h-10 px-4", sm: "h-8 px-3 text-sm", icon: "size-9" },
    },
    defaultVariants: { variant: "solid", size: "md" },
  },
);

type Props = React.ComponentProps<"button"> & VariantProps<typeof styles> & { asChild?: boolean };

export function Button({ className, variant, size, asChild, type = "button", ...props }: Props) {
  const Tag = asChild ? Slot.Root : "button";
  return <Tag type={asChild ? undefined : type} className={cn(styles({ variant, size }), className)} {...props} />;
}
