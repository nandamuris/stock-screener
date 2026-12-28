import { ButtonHTMLAttributes, forwardRef } from 'react'
import { cn } from '../../utils'

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'default' | 'outline'
  size?: 'default' | 'sm'
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = 'default', size = 'default', ...props }, ref) => {
    return (
      <button
        ref={ref}
        className={cn(
          'inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-terminal-green disabled:pointer-events-none disabled:opacity-50',
          variant === 'default'
            ? 'bg-terminal-green text-black hover:bg-terminal-green/90'
            : 'border border-terminal-border bg-terminal-card hover:bg-terminal-header text-terminal-text',
          size === 'default' ? 'h-10 px-4 py-2' : 'h-8 px-3',
          className
        )}
        {...props}
      />
    )
  }
)
Button.displayName = 'Button'

export interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {}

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

export const Select = ({ children, value, onValueChange }: { children: React.ReactNode, value: string, onValueChange: (v: string) => void }) => (
  <select
    value={value}
    onChange={(e) => onValueChange(e.target.value)}
    className="flex h-10 w-full items-center justify-between rounded-md border border-[#383d47] bg-[#161a22] px-3 py-2 text-sm placeholder:text-[#5b626e] focus:outline-none focus:ring-1 focus:ring-[#2ecc71] disabled:cursor-not-allowed disabled:opacity-50"
  >
    {children}
  </select>
)

export const SelectTrigger = ({ children, className }: { children: React.ReactNode, className?: string }) => <div className={cn("w-full", className)}>{children}</div>
export const SelectValue = ({ placeholder }: { placeholder: string }) => <span>{placeholder}</span>
export const SelectContent = ({ children }: { children: React.ReactNode }) => <>{children}</>
export const SelectItem = ({ value, children }: { value: string, children: React.ReactNode }) => <option value={value}>{children}</option>
