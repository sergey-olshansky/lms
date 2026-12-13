import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'
import Laboratory from '@/laboratory/Laboratory.vue'

const mocks = vi.hoisted(() => ({
	call: vi.fn(),
	push: vi.fn(),
	replace: vi.fn(),
}))
vi.mock('vue-router', () => ({ useRouter: () => mocks }))
vi.mock('frappe-ui', () => ({
	call: mocks.call,
	toast: { success: vi.fn(), error: vi.fn() },
}))
vi.mock('@/components/Layouts/pages/PageHeader.vue', () => ({
	default: { template: '<header />' },
}))
const mountPage = (teacher = true) =>
	mount(Laboratory, {
		global: {
			provide: { $user: { data: { is_instructor: teacher } } },
			stubs: { StudyDialog: { template: '<section><slot/></section>' } },
		},
	})
beforeEach(() => {
	vi.clearAllMocks()
	HTMLElement.prototype.scrollIntoView = vi.fn()
	mocks.call.mockImplementation(async (method) => {
		switch (method.split('.').pop()) {
			case 'catalog':
				return {
					slots: [{ slot: 1, title: 'Атом', source: 'ФИПИ' }],
					samples: [
						{ id: 'sample1', source: 'ФИПИ', title: 'Демоверсия', size: 45 },
					],
				}
			case 'choices':
				return {
					rows: ['A', 'B'].map((id) => ({
						id,
						source: 'ФИПИ',
						slot: 1,
						items: [{ label: '1', html: '<b>Условие</b>' }],
					})),
					more: false,
				}
			case 'create':
				return { name: 'new-test', group: 'variants' }
			default:
				throw Error(method)
		}
	})
})
it('keeps the bank out of the student route', async () => {
	mountPage(false)
	await flushPromises()
	expect(mocks.call).not.toHaveBeenCalled()
	expect(mocks.replace).toHaveBeenCalledWith({ name: 'Courses' })
})
it('saves a sample directly and returns to the quiz catalog', async () => {
	const page = mountPage()
	await flushPromises()
	await page.findAll('nav button')[1].trigger('click')
	expect(page.text()).toContain('Демоверсия')
	expect(page.text()).not.toContain('Сохранённые тесты')
	await page.get('.sample-grid .primary').trigger('click')
	await flushPromises()
	expect(mocks.call).toHaveBeenCalledWith('lms.lms.laboratory.api.create', {
		sample: 'sample1',
		keys: [],
	})
	expect(mocks.push).toHaveBeenCalledWith({
		name: 'Quizzes',
		query: { group: 'variants' },
	})
})
it('keeps a linked block selected for replacement', async () => {
	const page = mountPage()
	await flushPromises()
	await page.get('article button').trigger('click')
	await flushPromises()
	expect(page.text()).toContain('Заполнено 3')
	await page.get('.picked button').trigger('click')
	await page.get('article:not(.picked) button').trigger('click')
	await flushPromises()
	expect(page.get('.picked').text()).toContain('B')
	expect(page.text()).toContain('Заполнено 3')
})
