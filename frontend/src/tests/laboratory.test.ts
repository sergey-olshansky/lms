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
vi.mock('@/components/Modals/ImportChemedgePdfTrainerModal.vue', () => ({
	default: {
		props: ['modelValue'],
		template: '<div v-if="modelValue" data-testid="pdf-import" />',
	},
}))
const mountPage = (teacher = true) =>
	mount(Laboratory, {
		global: {
			mocks: { __: (text: string) => text },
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
					slots: [
						{ slot: 1, title: 'Атом', source: 'ФИПИ', total: 11, ready: 8 },
						{ slot: 1, title: 'Атом', source: 'Другой', total: 10, ready: 9 },
						{
							slot: 4,
							title: 'Химическая связь',
							source: 'Другой',
							total: 2,
							ready: 1,
						},
					],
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
	const page = mountPage(false)
	expect(page.find('.lucide-file-up').exists()).toBe(false)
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

it('opens the PDF importer from the shared laboratory header even without bank data', async () => {
	mocks.call.mockRejectedValueOnce(new Error('Bank unavailable'))
	const page = mountPage()
	await flushPromises()
	expect(page.find('[data-testid="pdf-import"]').exists()).toBe(false)
	await page.get('main > .between button').trigger('click')
	expect(page.get('[data-testid="pdf-import"]').exists()).toBe(true)
})

it('waits for missing keys and saves the same sample once', async () => {
	const page = mountPage()
	await flushPromises()
	await page.findAll('nav button')[1].trigger('click')
	vi.useFakeTimers()
	try {
		mocks.call.mockResolvedValueOnce({ pending: 2, total: 34 })
		await page.get('.sample-grid .primary').trigger('click')
		await flushPromises()
		expect(page.text()).toContain('Осталось 2 из 34')
		expect(mocks.push).not.toHaveBeenCalled()
		await vi.advanceTimersByTimeAsync(5000)
		expect(mocks.call).toHaveBeenLastCalledWith(
			'lms.lms.laboratory.api.create',
			{
				sample: 'sample1',
				keys: [],
				waiting: 1,
			}
		)
		expect(mocks.push).toHaveBeenCalledTimes(1)
	} finally {
		vi.useRealTimers()
		page.unmount()
	}
})

it('counts whole blocks, filters topics by source and switches the main list', async () => {
	const page = mountPage()
	await flushPromises()
	expect(page.get('.topic-volume').text()).toContain('11 блоков')
	await page.get('.browse').trigger('click')
	const fourth = page.findAll('button.topic-line')[1]
	expect(fourth.attributes('disabled')).toBeDefined()
	await page.get('.synthesis select').setValue('')
	await flushPromises()
	expect(page.get('.topic-volume').text()).toContain('21 блок')
	expect(page.get('.topic-volume').text()).toContain('Без ожидания · 17')
	expect(page.get('.synthesis option').text()).toContain('65 заданий')
	await fourth.trigger('click')
	await flushPromises()
	expect(page.get('.topic-volume').text()).toContain('2 задания')
	expect(page.get('.browse').attributes('aria-expanded')).toBe('false')
	expect(mocks.call).toHaveBeenLastCalledWith(
		'lms.lms.laboratory.api.choices',
		expect.objectContaining({ slot: 4, source: '' })
	)
})
