import * as React from 'react'
import { cn } from '../../utils'

const SelectContext = React.createContext<{
  value: string
  onValueChange: (v: string) => void
  open: boolean
  onOpenChange: (open: boolean) => void
} | null>(null)

export const Select = React.forwardRef<
  HTMLDivElement,
  React.HTMLAttributes<HTMLDivElement> & {
    value: string
    onValueChange: (v: string) => void
    className?: string
  }
>(({ value, onValueChange, className, children, ...props }, ref) => {
  const [open, setOpen] = React.useState(false)
  return (
    <SelectContext.Provider value={{ value, onValueChange, open, onOpenChange: setOpen }}>
      <div ref={ref} className={cn('relative inline-block w-full', className)} {...props}>
        {children}
      </div>
    </SelectContext.Provider>
  )
})
Select.displayName = 'Select'

export const SelectTrigger = React.forwardRef<
  HTMLButtonElement,
  React.HTMLAttributes<HTMLButtonElement>
>(({ className, children, ...props }, ref) => {
  const context = React.useContext(SelectContext)
  if (!context) throw new Error('SelectTrigger must be used within Select')
  const { value, open } = context
  return (
    <button
      ref={ref}
      onClick={() => context.onOpenChange(!open)}
      className={cn(
        'flex w-full items-center justify-between rounded-md border border-terminal-border bg-terminal-card px-3 py-2 text-sm placeholder:text-terminal-muted focus:outline-none focus:ring-1 focus:ring-terminal-green disabled:cursor-not-allowed disabled:opacity-50',
        open && 'border-terminal-green',
        className,
      )}
      {...props}
    >
      <span className="truncate">{children}</span>
    </button>
  )
})
SelectTrigger.displayName = 'SelectTrigger'

export const SelectContent = React.forwardRef<
  HTMLDivElement,
  React.HTMLAttributes<HTMLDivElement>
>(({ className, children, ...props }, ref) => {
  const context = React.useContext(SelectContext)
  if (!context) throw new Error('SelectContent must be used within Select')
  const { open, value, onValueChange } = context
  if (!open) return null
  return (
    <div
      ref={ref}
      className={cn(
        'absolute z-50 mt-2 w-full rounded-md border border-terminal-border bg-terminal-card py-1 text-base shadow-lg outline-none focus:outline-none',
        className,
      )}
      {...props}
    >
      {children}
    </div>
  )
})
SelectContent.displayName = 'SelectContent'

export const SelectItem = React.forwardRef<
  HTMLDivElement,
  React.HTMLAttributes<HTMLDivElement> & { value: string }
>(({ value, className, children, ...props }, ref) => {
  const context = React.useContext(SelectContext)
  if (!context) throw new Error('SelectItem must be used within Select')
  const { value: currentValue, onValueChange, onOpenChange } = context
  const isSelected = currentValue === value
  return (
    <div
      ref={ref}
      onClick={() => {
        onValueChange(value)
        onOpenChange(false)
      }}
      className={cn(
        'relative flex w-full cursor-pointer select-none items-center rounded-sm px-2 py-1.5 text-sm outline-none focus:bg-terminal-green/10 focus:text-terminal-green data-[disabled]:pointer-events-none data-[disabled]:opacity-50',
        isSelected && 'bg-terminal-green/10 text-terminal-green',
        className,
      )}
      {...props}
    >
      {children}
    </div>
  )
})
SelectItem.displayName = 'SelectItem'

export const SelectValue = ({ children, placeholder }: { children?: React.ReactNode; placeholder?: string }) => (
  <span>{children ?? placeholder}</span>
)
