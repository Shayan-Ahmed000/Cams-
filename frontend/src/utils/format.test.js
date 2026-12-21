import { describe, it, expect } from 'vitest'
import { APP_TIME_ZONE, formatDate, formatDateTime, todayDate, todayISO } from './format'

describe('Asia/Karachi date helpers', () => {
  it('uses the Karachi zone', () => {
    expect(APP_TIME_ZONE).toBe('Asia/Karachi')
  })

  it('shows a +05:00 timestamp as Karachi wall-clock time', () => {
    expect(formatDateTime('2026-12-21T09:17:00+05:00')).toBe('21 Dec 2026, 09:17 am')
  })

  it('converts a UTC timestamp to Karachi time (UTC+5)', () => {
    expect(formatDateTime('2026-12-21T04:17:00Z')).toBe('21 Dec 2026, 09:17 am')
    expect(formatDateTime('2026-12-20T20:30:00Z')).toBe('21 Dec 2026, 01:30 am')     // next calendar day in Karachi
  })

  it('does not shift plain calendar dates', () => {
    expect(formatDate('2026-12-20')).toBe('20 Dec 2026')
    expect(formatDateTime('2026-12-20')).toBe('20 Dec 2026')
  })

  it('handles empty and invalid values', () => {
    expect(formatDate(null)).toBe('—')
    expect(formatDateTime('')).toBe('—')
    expect(formatDateTime('not-a-date')).toBe('not-a-date')
  })

  it('todayISO is the Karachi day, ahead of UTC after 19:00 UTC', () => {
    expect(todayISO(new Date('2026-12-20T20:30:00Z'))).toBe('2026-12-21')
    expect(todayISO(new Date('2026-12-20T18:59:00Z'))).toBe('2026-12-20')
  })

  it('todayDate is local midnight of the Karachi day', () => {
    const d = todayDate(new Date('2026-12-20T20:30:00Z'))
    expect([d.getFullYear(), d.getMonth() + 1, d.getDate(), d.getHours()]).toEqual([2026, 12, 21, 0])
  })
})
