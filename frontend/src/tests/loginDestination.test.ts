import { readFileSync } from 'node:fs'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { sessionStore } from '@/stores/session'

vi.mock('frappe-ui', () => ({ createResource: (options: object) => options }))
vi.mock('@/stores/user', () => ({
	usersStore: () => ({ userResource: { reset: vi.fn(), reload: vi.fn() } }),
}))

const prepareLogin = new Function(
	'location',
	'localStorage',
	readFileSync('../lms/public/js/mytutor-login-return.js', 'utf8')
)

afterEach(() => {
	vi.unstubAllGlobals()
})

describe('mobile login destination', () => {
	it('discards the previous Desk address while keeping the full lesson URL', () => {
		const target = '/lms/courses/chem/learn/1-2?hw=123#solution'
		const url = new URL('/login', location.origin)
		url.searchParams.set('redirect-to', target)
		const localStorage = { removeItem: vi.fn() }
		prepareLogin(url, localStorage)
		expect(localStorage.removeItem).toHaveBeenCalledWith('last_visited')
		expect(url.searchParams.get('redirect-to')).toBe(target)
	})

	it.each(['/login?key=abc#forgot', '/other?redirect-to=/lms'])(
		'leaves unrelated navigation alone on %s',
		(path) => {
			const localStorage = { removeItem: vi.fn() }
			prepareLogin(new URL(path, location.origin), localStorage)
			expect(localStorage.removeItem).not.toHaveBeenCalled()
		}
	)

	it('sends logout to login with the configured LMS home instead of a private page', () => {
		setActivePinia(createPinia())
		const replace = vi.fn()
		vi.stubGlobal('location', { replace })
		vi.stubGlobal('lms_path', 'study')
		sessionStore().logout.onSuccess()
		expect(replace).toHaveBeenCalledWith('/login?redirect-to=%2Fstudy')
	})
})
