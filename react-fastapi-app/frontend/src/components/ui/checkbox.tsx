import { forwardRef } from 'react'
import { cn } from '../../utils'

export const Checkbox = forwardRef<HTMLInputElement, { checked: boolean; onCheckedChange: (checked: boolean) => void; className?: string; disabled?: boolean }>(
  ({ checked, onCheckedChange, className, disabled, ...props }, ref) => (
    <input
      type="checkbox"
      ref={ref}
      checked={checked}
      onChange={(e) => onCheckedChange(e.target.checked)}
      disabled={disabled}
      className={cn(
        'h-4 w-4 rounded border-2 border-[#383d47] bg-[#0e1117] text-[#2ecc71]',
        'focus:outline-none focus:ring-1 focus:ring-[#2ecc71]',
        'disabled:opacity-50 disabled:cursor-not-allowed',
        'hover:border-[#2ecc71]',
        'transition-colors',
        className
      )}
      {...props}
    />
  )
)
Checkbox.displayName = 'Checkbox'