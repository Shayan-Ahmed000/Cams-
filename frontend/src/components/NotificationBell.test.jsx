import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { fakeApi } from '../test/helpers'

let api
vi.mock('../utils/api', () => ({ get notificationsApi() { return api.notificationsApi } }))
import NotificationBell from './NotificationBell'

describe('NotificationBell', () => {
  beforeEach(() => { api = fakeApi() })

  it('shows the unread badge and lists notifications when opened', async () => {
    render(<NotificationBell pollMs={600000} />)
    const bell = await screen.findByRole('button', { name: /2 unread/i })
    expect(bell).toBeInTheDocument()
    fireEvent.click(bell)
    expect(await screen.findByText('Refund approved')).toBeInTheDocument()
    expect(screen.getByText('HIGH')).toBeInTheDocument()
  })

  it('marks one notification as read and updates the badge', async () => {
    render(<NotificationBell pollMs={600000} />)
    fireEvent.click(await screen.findByRole('button', { name: /2 unread/i }))
    fireEvent.click(await screen.findByText('Refund approved'))
    await waitFor(() => expect(api.notificationsApi.markRead).toHaveBeenCalledWith(1))
    expect(await screen.findByRole('button', { name: /1 unread/i })).toBeInTheDocument()
  })

  it('marks all as read', async () => {
    render(<NotificationBell pollMs={600000} />)
    fireEvent.click(await screen.findByRole('button', { name: /2 unread/i }))
    fireEvent.click(await screen.findByText(/Mark all read/i))
    await waitFor(() => expect(api.notificationsApi.markAllRead).toHaveBeenCalledTimes(1))
    expect(await screen.findByRole('button', { name: 'Notifications' })).toBeInTheDocument()
  })

  it('does not crash when the API fails', async () => {
    api.notificationsApi.list.mockRejectedValue(new Error('boom'))
    render(<NotificationBell pollMs={600000} />)
    fireEvent.click(await screen.findByRole('button', { name: 'Notifications' }))
    expect(await screen.findByText(/Could not load notifications/i)).toBeInTheDocument()
  })
})
