import { cn } from '../../utils'

export const Separator = ({ orientation = 'horizontal', className }: { orientation?: 'horizontal' | 'vertical'; className?: string }) => (
  <hr
    className={cn(
      'border-[#383d47]',
      orientation === 'horizontal' ? 'w-full' : 'h-6',
      className
    )}
  />
)