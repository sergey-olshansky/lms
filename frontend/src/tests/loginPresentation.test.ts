import { readFileSync } from 'node:fs'
import { describe, expect, it, vi, afterEach } from 'vitest'

const script = readFileSync(
	`${process.cwd()}/../lms/public/js/mytutor-login.js`,
	'utf8',
)

afterEach(() => {
	document.body.innerHTML = ''
	delete document.body.dataset.path
})

describe('native login presentation enhancement', () => {
	it('adds a non-submit keyboard toggle without replacing native field/handler; is idempotent', () => {
		vi.stubGlobal('__', (text: string) => text)
		document.body.dataset.path = 'login'
		document.body.innerHTML = `<div id="page-login"><div class="page_content"><div><section class="for-login"><div class="page-card-head"><h4>Login</h4></div><form class="form-login"><div class="password-field"><input id="login_password" type="password" autocomplete="current-password"><svg class="toggle-password" toggle="#login_password"><use href="#icon-eye"></use></svg></div></form></section></div></div></div>`
		const input = document.querySelector<HTMLInputElement>('#login_password')!
		const glyph = document.querySelector<SVGElement>('.toggle-password')!
		const handler = vi.fn(() => {
			input.type = input.type === 'password' ? 'text' : 'password'
		})
		glyph.addEventListener('click', handler)
		const run = () => {
			new Function(script)()
			document.dispatchEvent(new Event('DOMContentLoaded'))
		}
		run()
		const button = document.querySelector<HTMLButtonElement>(
			'.lms-password-toggle',
		)!
		expect(button.type).toBe('button')
		expect(button.getAttribute('aria-label')).toBe('Show password')
		button.click()
		expect(input.type).toBe('text')
		expect(button.getAttribute('aria-pressed')).toBe('true')
		expect(handler).toHaveBeenCalledTimes(1)
		glyph.dispatchEvent(new MouseEvent('click', { bubbles: true }))
		expect(input.type).toBe('password')
		expect(handler).toHaveBeenCalledTimes(2)
		expect(document.querySelector('#login_password')).toBe(input)
		expect(input.autocomplete).toBe('current-password')
		run()
		expect(document.querySelectorAll('.lms-password-toggle')).toHaveLength(1)
	})
	it('does not alter other website pages', () => {
		document.body.innerHTML = '<main>Other app</main>'
		new Function(script)()
		document.dispatchEvent(new Event('DOMContentLoaded'))
		expect(document.body.innerHTML).toBe('<main>Other app</main>')
	})
})

describe('periodic login grid', () => {
	function render(extra = '') {
		document.body.dataset.path = 'login'
		document.body.innerHTML = `<div id="page-login"><section class="for-login">
   <div class="login-content"><form class="form-login">
    <input id="login_email" autocomplete="username">
    <div class="password-field"><input id="login_password" type="password"></div>
    <div class="page-card-actions"><button type="submit">Continue</button>${extra}</div>
   </form></div></section><section class="for-forgot"><input id="forgot_email"></section></div>`
		const submit = document.querySelector<HTMLButtonElement>(
			'button[type=submit]',
		)!
		const email = document.querySelector('#login_email')
		new Function(script)()
		document.dispatchEvent(new Event('DOMContentLoaded'))
		return { submit, email }
	}

	it('preserves Frappe submission and leaves recovery and alternative providers alone', () => {
		const { submit, email } = render()
		expect(document.querySelector('#login_email')).toBe(email)
		expect(email?.getAttribute('placeholder')).toBe('Логин')
		expect(
			document.querySelector('#login_password')?.getAttribute('placeholder'),
		).toBe('Пароль')
		expect(
			document.querySelector('#forgot_email')?.hasAttribute('placeholder'),
		).toBe(false)
		const handler = vi.fn((e: Event) => e.preventDefault())
		document.querySelector('form')!.addEventListener('submit', handler)
		expect(document.querySelector('.lms-login-submit')).toBe(submit)
		submit.click()
		expect(handler).toHaveBeenCalledOnce()
		render('<button class="btn-ldap-login">LDAP</button>')
		expect(document.querySelector('.lms-elements')).toBeNull()
	})

	it('keeps 118 distinct elements outside the form on both grids', () => {
		render()
		new Function(script)()
		document.dispatchEvent(new Event('DOMContentLoaded'))
		const buttons = Array.from(
			document.querySelectorAll<HTMLButtonElement>('.lms-elements > button'),
		)
		expect(
			buttons.map((b) => Number(b.dataset.number)).sort((a, b) => a - b),
		).toEqual(Array.from({ length: 118 }, (_, i) => i + 1))
		expect(buttons.every((b) => b.type === 'button' && !b.form)).toBe(true)
		for (const [grid, start, end, left, right] of [
			['--phone', 1, 2, 2, 8],
			['--desktop', 2, 3, 3, 12],
		] as const) {
			const occupied = new Set<string>()
			for (const cell of document.querySelectorAll<HTMLElement>(
				'.lms-elements > :is(button,span)',
			)) {
				const position = cell.style.getPropertyValue(grid)
				const [row, col] = position.split('/').map(Number)
				expect(row >= start && row <= end && col >= left && col <= right).toBe(
					false,
				)
				occupied.add(position)
			}
			expect(occupied.size).toBe(120)
		}
	})

	it('switches descriptions and closes on Escape, outside click and close button', () => {
		render()
		const card = document.querySelector<HTMLElement>('#lms-element-info')!
		const iron =
			document.querySelector<HTMLButtonElement>('[data-number="26"]')!
		const gold =
			document.querySelector<HTMLButtonElement>('[data-number="79"]')!
		for (const button of [iron, gold]) {
			vi.spyOn(button, 'getBoundingClientRect').mockReturnValue(
				new DOMRect(80, 100, 32, 48),
			)
		}
		iron.click()
		expect(card.hidden).toBe(false)
		expect(card.textContent).toContain('Железо')
		gold.click()
		expect(card.textContent).toContain('Золото')
		expect(iron.getAttribute('aria-expanded')).toBe('false')
		document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
		expect(card.hidden).toBe(true)
		expect(document.activeElement).toBe(gold)
		iron.click()
		document.body.click()
		expect(card.hidden).toBe(true)
		iron.click()
		card.querySelector('button')!.click()
		expect(card.hidden).toBe(true)
	})
})
