import { ReactInputHTMLAttributes, forwardRef } from 'react'
import { cn } from '../../utils'

export interface InputProps extends ReactInputHTMLAttributes<HTMLInputElement> {}

export const Input = forwardRef<HTMLInputElement, InputProps>(
  ({ className, ...props }, ref) => {
    return (
      <input
        className={cn(
          'flex h-10 w-full rounded-md border border-[#383d47] bg-[#0e1117] px-3 py-2 text-sm text-[#d1d4dc] file:border-0 file:bg-transparent file:text-sm file:font-medium placeholder:text-[#5b626e] focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#2ecc71] disabled:cursor-not-allowed disabled:opacity-50',
          className
        )}
        ref={ref}
        {...props}
      />
    )
  }
)
Input.displayName = 'Input'
