import { CheckStatus, GRADE_CLASS, gradeOf, STATUS_TEXT } from '../lib/verification'
export const Pill = ({ s, rule }: { s: CheckStatus; rule?: string }) => (
  <span className={`inline-block whitespace-nowrap text-[11px] uppercase tracking-wider font-medium border px-2 py-0.5 ${GRADE_CLASS[gradeOf(s)]}`}>
    {rule ? `Verified under ${rule}` : STATUS_TEXT[s]}
  </span>
)
