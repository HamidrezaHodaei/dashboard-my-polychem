import type { VariantProps } from 'class-variance-authority'
import { cva } from 'class-variance-authority'

export { default as Badge } from './Badge.vue'

export const badgeVariants = cva(
  'inline-flex items-center justify-center rounded-lg border px-2.5 py-1 text-xs font-medium w-fit whitespace-nowrap shrink-0 [&>svg]:size-3 gap-1 [&>svg]:pointer-events-none focus-visible:border-ring focus-visible:ring-ring/50 focus-visible:ring-3 aria-invalid:ring-destructive/20 dark:aria-invalid:ring-destructive/40 aria-invalid:border-destructive transition-[color,box-shadow] overflow-hidden',
  {
    variants: {
      variant: {
        default:
          'border-2 border-[color-mix(in_oklab,var(--card)_84%,var(--foreground))] shadow-[0_1px_3px_color-mix(in_oklab,var(--foreground)_16%,transparent)] bg-primary text-primary-foreground [a&]:hover:bg-primary/90',
        secondary:
          'border-2 border-[color-mix(in_oklab,var(--card)_84%,var(--foreground))] shadow-[0_1px_3px_color-mix(in_oklab,var(--foreground)_16%,transparent)] bg-secondary text-secondary-foreground [a&]:hover:bg-secondary/90',
        outline: 'rounded-full text-foreground [a&]:hover:bg-accent [a&]:hover:text-accent-foreground',
        destructive: 'border-2 border-[color-mix(in_oklab,var(--card)_84%,var(--foreground))] shadow-[0_1px_3px_color-mix(in_oklab,var(--foreground)_16%,transparent)] bg-destructive text-white [a&]:hover:bg-destructive/90 focus-visible:ring-destructive/20 dark:focus-visible:ring-destructive/40 dark:bg-destructive/60',
        success: 'border-2 border-[color-mix(in_oklab,var(--card)_84%,var(--foreground))] shadow-[0_1px_3px_color-mix(in_oklab,var(--foreground)_16%,transparent)] bg-success text-white [a&]:hover:bg-success/90 focus-visible:ring-success/20 dark:focus-visible:ring-success/40 dark:bg-success/60',
        warning: 'border-2 border-[color-mix(in_oklab,var(--card)_84%,var(--foreground))] shadow-[0_1px_3px_color-mix(in_oklab,var(--foreground)_16%,transparent)] bg-warning text-white [a&]:hover:bg-warning/90 focus-visible:ring-warning/20 dark:focus-visible:ring-warning/40 dark:bg-warning/60',
        info: 'border-2 border-[color-mix(in_oklab,var(--card)_84%,var(--foreground))] shadow-[0_1px_3px_color-mix(in_oklab,var(--foreground)_16%,transparent)] bg-info text-white [a&]:hover:bg-info/90 focus-visible:ring-info/20 dark:focus-visible:ring-info/40 dark:bg-info/60',
      },
    },
    defaultVariants: {
      variant: 'default',
    },
  },
)
export type BadgeVariants = VariantProps<typeof badgeVariants>
