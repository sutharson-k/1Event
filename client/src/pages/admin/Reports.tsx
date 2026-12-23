import { useSearchParams } from 'react-router'
import { EmptyState, ErrorState, Field, Select, Skeleton, Table } from '../../components/ui'
import { api } from '../../services/api'
import { useQuery } from '../../services/useQuery'
import type { Department } from '../../types/api'
import { getAll } from '../student/lib'
import { useStaff } from './context'
import { BarChart } from './shared/BarChart'
import { PageHead } from './shared/PageHead'
import styles from './shared/shared.module.scss'
import { Stat } from './shared/Stat'
import type { ReportSummary } from './types'

const percent = (share: number | null) => (share === null ? 'No data' : `${Math.round(share * 1000) / 10}%`)
const monthName = (month: string) => new Intl.DateTimeFormat('en-IN', { month: 'short', year: 'numeric', timeZone: 'UTC' }).format(Date.parse(`${month}-01T00:00:00Z`))

export default function Reports() {
  const staff = useStaff()
  const [params, setParams] = useSearchParams()
  const departmentId = params.get('departmentId') ?? ''
  const departments = useQuery('departments/all', () => getAll<Department>('/departments'))
  const report = useQuery(`admin/reports?${departmentId}`, () => api.get<ReportSummary>('/admin/reports/summary', { departmentId }))
  const choices = departments.data?.filter((item) => staff.role === 'super_admin' || staff.departmentIds.includes(item.id)) ?? []
  const data = report.data

  return (
    <div className={styles.page}>
      <PageHead title="Reports" body="Published and archived events. Counts update each time you open this page." />
      {choices.length > 1 && (
        <div className={styles.filters}>
          <Field label="Department">
            <Select value={departmentId} onChange={(event) => setParams(event.target.value ? { departmentId: event.target.value } : {})}>
              <option value="">All departments</option>
              {choices.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </Select>
          </Field>
        </div>
      )}
      {report.error ? <ErrorState error={report.error} onRetry={report.reload} />
        : !data ? <Skeleton height={480} />
          : data.totals.events === 0 ? <EmptyState title="Nothing to report yet" body="Figures appear once an event is published." />
            : (
              <>
                <dl className={styles.stats}>
                  <Stat label="Events" value={data.totals.events} note={data.totals.cancelledEvents ? `${data.totals.cancelledEvents} cancelled` : undefined} />
                  <Stat label="Registrations" value={data.totals.registrations} note={data.totals.cancelledRegistrations ? `${data.totals.cancelledRegistrations} cancelled` : undefined} />
                  <Stat label="Attended" value={data.totals.attended} />
                  <Stat label="Seats filled" value={percent(data.totals.capacityUse)} note={`of ${data.totals.capacity.toLocaleString('en-IN')} seats`} />
                  <Stat label="Turnout" value={percent(data.totals.conversion)} note="at finished events" />
                </dl>
                <AttendanceSplit counts={data.attendance} />
                <div className={styles.charts}>
                  <BarChart title="Registrations by month" note="By the month the event starts." valueLabel="Registrations" detailLabel="Attended" empty="No registrations yet." bars={data.byMonth.map((row) => ({ key: row.month, label: monthName(row.month), value: row.registrations, detail: `${row.attended} attended` }))} />
                  <BarChart title="Registrations by year of study" valueLabel="Registrations" empty="No registrations yet." bars={data.byYear.map((row) => ({ key: String(row.studyYear), label: row.studyYear ? `Year ${row.studyYear}` : 'Not given', value: row.registrations }))} />
                  {data.byDepartment.length > 1 && (
                    <BarChart title="Registrations by department" valueLabel="Registrations" detailLabel="Seats filled" empty="No departments yet." bars={[...data.byDepartment].sort((a, b) => b.registrations - a.registrations).map((row) => ({ key: row.departmentId, label: row.code || row.name, value: row.registrations, detail: `${percent(row.capacityUse)} of seats filled` }))} />
                  )}
                  <BarChart title="Most popular events" note="Up to ten." valueLabel="Registrations" detailLabel="Attended and seats" empty="No registrations yet." bars={data.popularEvents.map((row) => ({ key: row.id, label: row.title, value: row.registrations, detail: `${row.attended} attended, ${row.capacity} seats` }))} />
                </div>
              </>
            )}
    </div>
  )
}

const PARTS = [
  { key: 'present', label: 'Present' },
  { key: 'absent', label: 'Absent' },
  { key: 'unmarked', label: 'Not marked' },
] as const

function AttendanceSplit({ counts }: { counts: ReportSummary['attendance'] }) {
  const total = counts.present + counts.absent + counts.unmarked
  if (total === 0) return null
  const share = (value: number) => percent(value / total)
  return (
    <section className={styles.chart} aria-labelledby="attendance-split">
      <h2 id="attendance-split">Attendance of confirmed registrations</h2>
      <div className={styles.split} aria-hidden="true">
        {PARTS.filter((part) => counts[part.key] > 0).map((part) => (
          <span key={part.key} data-part={part.key} style={{ flexGrow: counts[part.key] }} title={`${part.label}: ${counts[part.key]} (${share(counts[part.key])})`} />
        ))}
      </div>
      <Table
        caption="Attendance"
        rows={[...PARTS]}
        rowKey={(part) => part.key}
        empty=""
        columns={[
          { key: 'label', header: 'Mark', render: (part) => <span className={styles.legend}><i data-part={part.key} aria-hidden="true" />{part.label}</span> },
          { key: 'count', header: 'Students', align: 'right', render: (part) => counts[part.key].toLocaleString('en-IN') },
          { key: 'share', header: 'Share', align: 'right', render: (part) => share(counts[part.key]) },
        ]}
      />
    </section>
  )
}
