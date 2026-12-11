import { Accordion, Stack, Text } from '@mantine/core'
import { fmtDateTime } from '../api'
import { REVISION_ACTIONS, type Revision } from '../timesheet'

/** Historia zmian karty – każda zmiana statusu i korekta (z powodem). */
export default function RevisionList({ revisions }: { revisions: Revision[] }) {
  if (!revisions.length) return null
  return (
    <Accordion variant="contained">
      <Accordion.Item value="h">
        <Accordion.Control>Historia zmian ({revisions.length})</Accordion.Control>
        <Accordion.Panel>
          <Stack gap={6}>
            {revisions.map((r) => (
              <div key={r.revision_no}>
                <Text size="sm">
                  {fmtDateTime(r.changed_at)} · <b>{REVISION_ACTIONS[r.action] ?? r.action}</b>
                  {r.user && ` · ${r.user}`}
                </Text>
                {r.reason && (
                  <Text size="xs" c="dimmed">
                    {r.reason}
                  </Text>
                )}
              </div>
            ))}
          </Stack>
        </Accordion.Panel>
      </Accordion.Item>
    </Accordion>
  )
}
