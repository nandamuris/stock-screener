import { ReactInputHTMLAttributes, forwardRef } from 'react'
import { cn } from '../../utils'

export interface InputProps extends ReactInputHTMLAttributes<HTMLInputElement> {}

export const Input = forwardRef<HTMLInputElement, InputProps>(
  ({ className, ...props }, ref) => {
    return (
      <input
        className={cn(
          'flex h-10 w-full rounded-md border border-terminal-border bg-terminal-bg px-3 py-2 text-sm text-terminal-text file:border-0 file:bg-transparent file:text-sm file:font-medium placeholder:text-terminal-muted focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-terminal-green disabled:cursor-not-allowed disabled:opacity-50',
          className
        )}
        ref={ref}
        {...props}
      />
    )
  }
)
Input.displayName = 'Input'
