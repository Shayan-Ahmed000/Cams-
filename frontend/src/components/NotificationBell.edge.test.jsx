import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, waitFor, fireEvent, act } from '@testing-library/react'
import { fakeApi } from '../test/helpers'

let api
vi.mock('../utils/api', () => ({ get notificationsApi() { return api.notificationsApi } }))
import NotificationBell from './NotificationBell'

describe('NotificationBell edge cases', () => {
  beforeEach(() => { api = fakeApi() })
  afterEach(() => { vi.useRealTimers() })

  it('polls once on mount, then once per interval (never twice)', async () => {
    vi.useFakeTimers()
    render(<NotificationBell pollMs={1000} />)
    await act(async () => { await Promise.resolve() })
    expect(api.notificationsApi.list).toHaveBeenCalledTimes(1)
    await act(async () => { await vi.advanceTimersByTimeAsync(3000) })
    expect(api.notificationsApi.list).toHaveBeenCalledTimes(4)
  })

  it('stops polling when unmounted (no leaked interval)', async () => {
    vi.useFakeTimers()
    const { unmount } = render(<NotificationBell pollMs={1000} />)
    await act(async () => { await Promise.resolve() })
    unmount()
    const before = api.notificationsApi.list.mock.calls.length
    await act(async () => { await vi.advanceTimersByTimeAsync(10000) })
    expect(api.notificationsApi.list).toHaveBeenCalledTimes(before)
    expect(vi.getTimerCount()).toBe(0)
  })

  it('removes document listeners when closed and when unmounted', async () => {
    const add = vi.spyOn(document, 'addEventListener')
    const remove = vi.spyOn(document, 'removeEventListener')
    const { unmount } = render(<NotificationBell pollMs={600000} />)
    fireEvent.click(await screen.findByRole('button', { name: /unread/i }))
    expect(add).toHaveBeenCalledWith('mousedown', expect.any(Function))
    unmount()
    expect(remove).toHaveBeenCalledWith('mousedown', expect.any(Function))
    expect(remove).toHaveBeenCalledWith('keydown', expect.any(Function))
    add.mockRestore(); remove.mockRestore()
  })

  it('a failed poll keeps the old list and the next poll recovers', async () => {
    vi.useFakeTimers()
    render(<NotificationBell pollMs={1000} />)
    await act(async () => { await Promise.resolve() })
    expect(screen.getByRole('button', { name: /2 unread/i })).toBeInTheDocument()
    api.notificationsApi.list.mockRejectedValueOnce(new Error('network'))
    await act(async () => { await vi.advanceTimersByTimeAsync(1000) })
    expect(screen.getByRole('button', { name: /2 unread/i })).toBeInTheDocument()
    api.notificationsApi.list.mockResolvedValue({ data: { total: 0, unread: 0, items: [] } })
    await act(async () => { await vi.advanceTimersByTimeAsync(1000) })
    expect(screen.getByRole('button', { name: 'Notifications' })).toBeInTheDocument()
  })

  it.each([
    ['null body', { data: null }],
    ['items not an array', { data: { items: 'oops', unread: 'x' } }],
    ['missing fields', { data: {} }],
  ])('malformed payload (%s) does not crash', async (_n, payload) => {
    api.notificationsApi.list.mockResolvedValue(payload)
    render(<NotificationBell pollMs={600000} />)
    fireEvent.click(await screen.findByRole('button', { name: 'Notifications' }))
    expect(await screen.findByText(/all caught up/i)).toBeInTheDocument()
  })

  it('bad or missing timestamps and unknown priority render without throwing', async () => {
    api.notificationsApi.list.mockResolvedValue({ data: { unread: 1, items: [
      { notification_id: 7, title: 'No date', message: 'm', priority: 'WEIRD', is_read: 0, created_at: 'not-a-date' },
      { notification_id: 8, title: 'Null date', message: 'm', priority: null, is_read: 1, created_at: null },
    ] } })
    render(<NotificationBell pollMs={600000} />)
    fireEvent.click(await screen.findByRole('button', { name: /1 unread/i }))
    expect(await screen.findByText('No date')).toBeInTheDocument()
    expect(screen.getByText('Null date')).toBeInTheDocument()
  })

  it('caps a huge badge at 99+', async () => {
    api.notificationsApi.list.mockResolvedValue({ data: { unread: 1234, items: [] } })
    render(<NotificationBell pollMs={600000} />)
    expect(await screen.findByText('99+')).toBeInTheDocument()
  })

  it('mark-read failure re-syncs from the server instead of leaving a wrong badge', async () => {
    api.notificationsApi.markRead.mockRejectedValue(new Error('500'))
    render(<NotificationBell pollMs={600000} />)
    fireEvent.click(await screen.findByRole('button', { name: /2 unread/i }))
    const calls = api.notificationsApi.list.mock.calls.length
    fireEvent.click(await screen.findByText('Refund approved'))
    await waitFor(() => expect(api.notificationsApi.list.mock.calls.length).toBeGreaterThan(calls))
    expect(await screen.findByRole('button', { name: /2 unread/i })).toBeInTheDocument()
  })

  it('mark-all failure re-syncs too', async () => {
    api.notificationsApi.markAllRead.mockRejectedValue(new Error('500'))
    render(<NotificationBell pollMs={600000} />)
    fireEvent.click(await screen.findByRole('button', { name: /2 unread/i }))
    fireEvent.click(await screen.findByText(/Mark all read/i))
    expect(await screen.findByRole('button', { name: /2 unread/i })).toBeInTheDocument()
  })

  it('clicking an already-read item sends nothing', async () => {
    api.notificationsApi.list.mockResolvedValue({ data: { unread: 1, items: [
      { notification_id: 1, title: 'Old', message: 'm', priority: 'LOW', is_read: 1, created_at: new Date().toISOString() },
      { notification_id: 2, title: 'New', message: 'm', priority: 'LOW', is_read: 0, created_at: new Date().toISOString() }] } })
    render(<NotificationBell pollMs={600000} />)
    fireEvent.click(await screen.findByRole('button', { name: /1 unread/i }))
    fireEvent.click(await screen.findByText('Old'))
    expect(api.notificationsApi.markRead).not.toHaveBeenCalled()
  })

  it('closes on outside click and on Escape, stays open on inside click', async () => {
    render(<div><span>outside</span><NotificationBell pollMs={600000} /></div>)
    const bell = await screen.findByRole('button', { name: /unread/i })
    fireEvent.click(bell)
    await act(async () => {})                    // opening re-fetches the list: let that state update land inside act()
    expect(bell).toHaveAttribute('aria-expanded', 'true')
    fireEvent.mouseDown(screen.getByText('Notifications'))
    expect(bell).toHaveAttribute('aria-expanded', 'true')
    fireEvent.mouseDown(screen.getByText('outside'))
    expect(bell).toHaveAttribute('aria-expanded', 'false')
    fireEvent.click(bell)
    await act(async () => {})
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(bell).toHaveAttribute('aria-expanded', 'false')
  })

  it('mark-all is disabled when nothing is unread', async () => {
    api.notificationsApi.list.mockResolvedValue({ data: { unread: 0, items: [] } })
    render(<NotificationBell pollMs={600000} />)
    fireEvent.click(await screen.findByRole('button', { name: 'Notifications' }))
    await act(async () => {})
    expect(screen.getByText(/Mark all read/i).closest('button')).toBeDisabled()
  })
})
