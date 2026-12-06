import { Button, Collapse, Stack } from '@mantine/core'
import { useDisclosure } from '@mantine/hooks'
import { IconChevronDown, IconChevronRight } from '@tabler/icons-react'
import type { ReactNode } from 'react'

/** Rzadziej używane pola formularza schowane pod „Więcej”. */
export function MoreOptions({ children, label = 'Więcej', defaultOpened = false }: { children: ReactNode; label?: string; defaultOpened?: boolean }) {
  const [opened, { toggle }] = useDisclosure(defaultOpened)
  return (
    <div>
      <Button
        variant="subtle"
        color="gray"
        size="compact-sm"
        px={4}
        onClick={toggle}
        leftSection={opened ? <IconChevronDown size={14} /> : <IconChevronRight size={14} />}
        aria-expanded={opened}
      >
        {label}
      </Button>
      <Collapse in={opened}>
        <Stack mt="sm">{children}</Stack>
      </Collapse>
    </div>
  )
}
