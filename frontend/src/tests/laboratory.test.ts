import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'
import { sharedInstruction } from '@/utils/quizPaper'
import safeHtml from '@/directives/safeHtml'
import Laboratory from '@/laboratory/Laboratory.vue'

const mocks = vi.hoisted(() => ({
	currentRoute: { value: {} },
	call: vi.fn(),
	push: vi.fn(),
	replace: vi.fn(),
}))
vi.mock('vue-router', () => ({ useRouter: () => mocks }))
vi.mock('frappe-ui', () => ({
	call: mocks.call,
	Checkbox: {
		props: ['modelValue', 'label'],
		template: '<label><input type="checkbox" :checked="modelValue" @change="$emit(\'update:modelValue\', $event.target.checked)" />{{label}}</label>',
	},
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
			directives: { safeHtml },
			mocks: { __: (text: string) => text },
			provide: { $user: { data: { is_instructor: teacher } } },
			stubs: { StudyDialog: { template: '<section><slot/></section>' } },
		},
	})
beforeEach(() => {
	vi.clearAllMocks()
	mocks.currentRoute.value = {}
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
						items: [{
							label: '1',
							html: '<b>Условие</b>',
							source_link: {
								label: 'ФИПИ · № 1',
								url: id === 'A' ? 'https://ege.fipi.ru/bank/' : 'javascript:alert(1)',
							},
						}],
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
it('links to an HTTPS publisher without selecting the question', async () => {
	const page = mountPage()
	await flushPromises()
	expect(page.findAll('article a')).toHaveLength(1)
	const link = page.get('article a')
	expect(link.attributes()).toMatchObject({
		href: 'https://ege.fipi.ru/bank/',
		target: '_blank',
		rel: 'noopener noreferrer',
		'aria-label': expect.stringContaining('ФИПИ · № 1'),
	})
	expect(page.get('.meter').text()).toContain('0 из 34')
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
	expect(page.get('.meter').text()).toContain('3 из 34')
	expect(page.get('.picked button').text()).toBe('Убрать')
	await page.get('article:not(.picked) button').trigger('click')
	await flushPromises()
	expect(page.get('.picked').text()).toContain('B')
	expect(page.get('.meter').text()).toContain('3 из 34')
})

it('opens the PDF importer from the shared laboratory header even without bank data', async () => {
	mocks.call.mockRejectedValueOnce(new Error('Bank unavailable'))
	const page = mountPage()
	await flushPromises()
	expect(page.find('[data-testid="pdf-import"]').exists()).toBe(false)
	await page.get('main > .between button').trigger('click')
	expect(page.get('[data-testid="pdf-import"]').exists()).toBe(true)
})

it('asks before saving a sample with unverified keys', async () => {
	const page = mountPage()
	await flushPromises()
	await page.findAll('nav button')[1].trigger('click')
	mocks.call.mockResolvedValueOnce({ manual: ['4', '7'] })
	await page.get('.sample-grid .primary').trigger('click')
	await flushPromises()
	expect(page.text()).toContain('№ 4, 7')
	expect(mocks.push).not.toHaveBeenCalled()
	await page.get('[data-testid="manual-save"]').trigger('click')
	await flushPromises()
	expect(mocks.call).toHaveBeenLastCalledWith('lms.lms.laboratory.api.create',
		{ sample: 'sample1', keys: [], allow_manual: 1 })
	expect(mocks.push).toHaveBeenCalledTimes(1)
	page.unmount()
})

it('counts whole blocks, filters topics by source and switches the main list', async () => {
	const page = mountPage()
	await flushPromises()
	expect(page.get('.topic-volume').text()).toContain('11 блоков')
	await page.get('.browse').trigger('click')
	const fourth = page.findAll('button.topic-line')[1]
	expect(fourth.attributes('disabled')).toBeDefined()
	expect(page.text()).not.toContain('Выбрать готовый тест')
	expect(page.findAll('button.topic-line')).toHaveLength(31)
	expect(page.get('button.topic-line').text()).toContain('11')
	await page.get('.synthesis select').setValue('')
	await flushPromises()
	expect(page.get('.topic-volume').text()).toContain('21 блок')
	expect(page.get('.topic-volume').text()).toContain('17 с подтверждёнными ключами')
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

it('previews learner inputs without creating an attempt or sending answers', async () => {
	String.prototype.format = function (...args: unknown[]) {
		return this.replace(/\{(\d+)\}/g, (_match: string, index: number) =>
			String(args[index])
		)
	}
	const page = mountPage()
	await flushPromises()
	await page.get('article button').trigger('click')
	await flushPromises()
	const common =
		'<table><tr><td>Для выполнения заданий используйте ряд элементов</td></tr></table>'
	const items = [
		{ type: 'Choices', option_1: '1', option_2: '2', multiple: 1 },
		{ type: 'User Input' },
		{ type: 'Open Ended' },
	].map((controls, i) => ({
		controls,
		label: String(i + 1),
		html: common + '<p>Задание ' + i + '</p>',
		source_link: { url: 'https://stepenin.ru/' + i, label: 'Задание ' + i },
	}))
	mocks.call.mockResolvedValueOnce([{ id: 'A', items }])
	await page.get('.footer button').trigger('click')
	await flushPromises()
	expect(page.findAll('.paper-item')).toHaveLength(3)
	expect(page.findAll('.paper-head a').map(a => a.attributes('href'))).toEqual(
		items.map(item => item.source_link.url),
	)
	expect(page.findAll('details.common')).toHaveLength(2)
	expect(page.get('details.common').text()).toContain('ряд элементов')
	await page.get('.options input').setValue(true)
	expect(page.get('.entry b').text()).toBe('1')
	await page.get('textarea').setValue('42')
	expect(page.get('.written').exists()).toBe(true)
	expect(page.find('.check-now').exists()).toBe(false)
	expect(mocks.call).toHaveBeenLastCalledWith(
		'lms.lms.laboratory.api.preview',
		{ keys: ['A'] }
	)
})

it('only combines identical shared conditions in a linked block', async () => {
	const page = mountPage()
	await flushPromises()
	const row = (id: string, last: string) => ({
		id,
		source: 'ФИПИ',
		slot: 1,
		items: ['Na', 'Na', last].map((text, i) => ({
			label: String(i + 1),
			html:
				'<table><tr><td>Для выполнения заданий ' +
				text +
				'</td></tr></table><p>Задание ' +
				i +
				'</p>',
		})),
	})
	mocks.call.mockResolvedValueOnce({
		rows: [row('A', 'Na'), row('B', 'K')],
		more: false,
	})
	await page.get('.synthesis select').setValue('')
	await flushPromises()
	const [same, different] = page.findAll('article')
	expect(same.findAll('table')).toHaveLength(1)
	expect(same.text()).toContain('Задание 2')
	expect(different.findAll('table')).toHaveLength(3)
})

it('retains the selection across layout remounts only within the current visit', async () => {
	const desktop = mountPage()
	await flushPromises()
	await desktop.get('.synthesis select').setValue('')
	await flushPromises()
	await desktop.get('article button').trigger('click')
	await flushPromises()
	desktop.unmount()
	const mobile = mountPage()
	await flushPromises()
	expect(mobile.get('.meter').text()).toContain('3 из 34')
	expect(mobile.get('.picked').text()).toContain('A')
	expect(mocks.call).toHaveBeenLastCalledWith(
		'lms.lms.laboratory.api.choices',
		expect.objectContaining({ selected: 'A', source: '' })
	)
	mobile.unmount()
	mocks.currentRoute.value = {}
	const next = mountPage()
	await flushPromises()
	expect(next.get('.meter').text()).toContain('0 из 34')
})

it('shares complete paragraph and nested instructions, keeping each question intact', () => {
	for (const prefix of [
		'<p>Для выполнения заданий 1–3 используйте ряд химических элементов:</p> <p>1) Sn 2) K 3) B 4) C 5) Ca</p>',
		'<div><div><p>Для выполнения заданий 1–3</p><div>1. Na 2. Li 3. K 4. H 5. N</div></div></div>',
		'<div><p>Дан следующий перечень веществ: хлор, бром, вода.</p></div>',
		'<p>Для выполнения задания используйте перечень веществ: хлор, бром, вода.</p>',
	]) {
		const questions = ['A', 'B', 'C'].map(
			(q) => prefix + '<p>Выберите ' + q + '</p>'
		)
		expect(sharedInstruction(questions)).toBe(prefix)
	}
})
it('keeps prompts with differing element orders, images or no separate question', () => {
	const intro =
		'<p>Для выполнения заданий 1–3 используйте ряд химических элементов:</p>'
	expect(
		sharedInstruction([
			intro + '<p>1) Na 2) H</p>',
			intro + '<p>1) H 2) Na</p>',
		])
	).toBe('')
	const image = '<div>Для выполнения заданий <img src="/a.png"></div>'
	expect(sharedInstruction([image + '<p>A</p>', image + '<p>B</p>'])).toBe('')
	expect(sharedInstruction([intro, intro])).toBe('')
})

it('zooms a complete diagram in the picker without changing selection', async () => {
	const page = mountPage()
	await flushPromises()
	mocks.call.mockResolvedValueOnce({
		rows: [
			{
				id: 'scheme',
				slot: 1,
				source: 'ФИПИ',
				items: [{ label: '32', html: '<img src="data:image/png;base64,AAAA"/>' }],
			},
		],
		more: false,
	})
	await page.get('.synthesis select').setValue('')
	await flushPromises()
	const zoom = page.get('article button.zoom')
	expect(page.find('article img').exists()).toBe(true)
	await zoom.trigger('click')
	expect(zoom.attributes('aria-pressed')).toBe('true')
	expect(page.find('.question.expanded').exists()).toBe(true)
	await zoom.trigger('click')
	expect(page.find('.question.expanded').exists()).toBe(false)
	expect(page.get('.meter').text()).toContain('0 из 34')
})

it('isolates OGE drafts and selects the 18–19 block as two questions', async () => {
	const Wrapper = (await import('@/laboratory/ExamLaboratory.vue')).default
	const fallback = mocks.call.getMockImplementation()!
	mocks.call.mockImplementation(async (method, args) => {
		if (args?.exam !== 'oge') return fallback(method, args)
		if (method.endsWith('catalog'))
			return {
				slots: [1, 18, 20, 23].map((slot) => ({
					slot,
					title: 'ОГЭ ' + slot,
					source: 'Тест',
					total: 4,
					ready: 3,
				})),
				samples: [],
			}
		return {
			rows: [
				{
					id: 'oge:test',
					slot: args.slot,
					source: 'Тест',
					items: [
						{ label: '18', html: 'Текст' },
						{ label: '19', html: 'Вопрос' },
					],
				},
			],
		}
	})
	const page = mount(Wrapper, {
		global: {
			directives: { safeHtml },
			mocks: { __: (text: string) => text },
			provide: { $user: { data: { is_instructor: true } } },
			stubs: { StudyDialog: true },
		},
	})
	await flushPromises()
	await page.get('article button').trigger('click')
	await flushPromises()
	await page.findAll('.exams button')[1].trigger('click')
	await flushPromises()
	expect(page.text()).toContain('23 задания · 180 минут · 38 баллов')
	expect(page.findAll('.topic-line')).toHaveLength(22)
	await page.findAll('button.topic-line')[17].trigger('click')
	await flushPromises()
	expect(mocks.call).toHaveBeenLastCalledWith(
		'lms.lms.laboratory.api.choices',
		expect.objectContaining({ slot: 18, exam: 'oge' }),
	)
	await page.get('article button').trigger('click')
	await flushPromises()
	expect(page.get('.meter').text()).toContain('2 из 23')
	await page.findAll('.exams button')[0].trigger('click')
	await flushPromises()
	expect(page.get('.meter').text()).toContain('3 из 34')
	await page.findAll('.exams button')[1].trigger('click')
	await flushPromises()
	expect(page.get('.meter').text()).toContain('2 из 23')
	page.unmount()
})

it('keeps variant and trainer drafts separate and removes only the chosen question', async () => {
	const page = mountPage()
	await flushPromises()
	const mode = page.get('[role=switch]')
	expect(mode.attributes('aria-checked')).toBe('true')
	expect(page.find('.synthesis button').exists()).toBe(false)
	await page.get('article button').trigger('click')
	await flushPromises()
	await mode.trigger('click')
	await flushPromises()
	expect(page.findAll('.topic-line')).toHaveLength(34)
	expect(page.get('.meter').text()).toContain('Всего · 0')
	for (const b of page.findAll('article button')) await b.trigger('click')
	expect(page.findAll('.picked')).toHaveLength(2)
	await page.get('.picked button').trigger('click')
	expect(page.get('.meter').text()).toContain('Всего · 1')
	expect(page.get('.picked').text()).toContain('B')
	await mode.trigger('click')
	await flushPromises()
	expect(page.get('.meter').text()).toContain('3 из 34')
	await mode.trigger('click')
	await flushPromises()
	expect(page.get('.picked').text()).toContain('B')
	await page.get('.footer .primary').trigger('click')
	expect(page.get('label input').element.value).toContain('Тренажёр')
	await page.get('label + p + button').trigger('click')
	await flushPromises()
	expect(mocks.call).toHaveBeenLastCalledWith(
		'lms.lms.laboratory.api.create',
		expect.objectContaining({ trainer: 1, keys: [{ slot: 1, id: 'B' }] }),
	)
	page.unmount()
})

it('synthesizes 10 first, 10 third and 15 seventh questions from the selected source', async () => {
	const slots = Array.from({ length: 34 }, (_, i) => i + 1)
		.filter((n) => ![2, 3, 30].includes(n))
		.map((slot) => ({
			slot,
			source: 'ФИПИ',
			title: 'Тема ' + slot,
			total: 20,
			ready: 20,
		}))
	mocks.call.mockResolvedValueOnce({ slots, samples: [] })
	const page = mountPage()
	await flushPromises()
	await page.get('aside .synthesize').trigger('click')
	expect(page.text()).toContain('Заполнено 0 из 34')
	await page
		.findAll('button')
		.find((b) => b.text() === 'Отмена')!
		.trigger('click')
	await page.get('[role=switch]').trigger('click')
	await flushPromises()
	await page.get('article button').trigger('click')
	await page.get('aside .synthesize').trigger('click')
	const inputs = page.findAll('.plan input')
	expect(inputs).toHaveLength(34)
	expect(inputs[0].element.value).toBe('1')
	await inputs[0].setValue(10)
	await inputs[2].setValue(10)
	await inputs[6].setValue(21)
	expect(page.get('.inline-row .primary').attributes('disabled')).toBeDefined()
	await inputs[6].setValue(15)
	expect(page.text()).toContain('Всего вопросов · 35')
	await page.get('.planner .link').trigger('click')
	expect(
		page.findAll<HTMLInputElement>('.plan input').map((field) => field.element.value),
	).toEqual(['10', '10', '15'])
	await inputs[2].setValue('')
	expect(page.findAll('.plan input')).toHaveLength(3)
	await inputs[2].setValue(10)
	const counts = [
		{ slot: 1, count: 10 },
		{ slot: 3, count: 10 },
		{ slot: 7, count: 15 },
	]
	const entries = counts.flatMap(({ slot, count }) =>
		Array.from({ length: count }, (_, i) => ({
			slot,
			id: slot === 1 && !i ? 'A' : slot + '-' + i,
			source: 'ФИПИ',
		})),
	)
	mocks.call.mockResolvedValueOnce(entries).mockResolvedValueOnce([])
	await page.get('.inline-row .primary').trigger('click')
	await flushPromises()
	expect(mocks.call).toHaveBeenCalledWith('lms.lms.laboratory.api.synthesize', {
		keys: [{ slot: 1, id: 'A' }],
		selected_sources: ['ФИПИ'],
		counts,
	})
	expect(page.get('.meter').text()).toContain('Всего · 35')
	const topics = page.findAll('.chosen button')
	expect(topics.map((b) => b.text())).toEqual([
		'№ 1 × 10',
		'№ 3 × 10',
		'№ 7 × 15',
	])
	mocks.call.mockResolvedValueOnce([])
	await topics[2].trigger('click')
	await flushPromises()
	expect(page.get('.topic-volume').text()).toContain('В тренажёре по теме · 15')
	expect(page.get('.footer .primary').attributes('disabled')).toBeUndefined()
	mocks.call.mockResolvedValueOnce([])
	await page.get('.footer button').trigger('click')
	await flushPromises()
	expect(mocks.call).toHaveBeenLastCalledWith(
		'lms.lms.laboratory.api.preview',
		{ trainer: 1, keys: entries.map(({ slot, id }) => ({ slot, id })) },
	)
	page.unmount()
})

it('starts both synthesis dialogs with all publishers and recalculates limits from the checkboxes', async () => {
	const page = mountPage()
	await flushPromises()
	await page.get('aside .synthesize').trigger('click')
	const boxes = () => page.findAll<HTMLInputElement>('.publishers input')
	expect(boxes().map((b) => b.element.checked)).toEqual([true, true, true])
	await boxes()[0].setValue(false)
	expect(page.text()).toContain('Выберите хотя бы один источник')
	await boxes()[2].setValue(true)
	expect(page.text()).toContain('покрывают 4 из 34')
	await page
		.findAll('button')
		.find((b) => b.text() === 'Отмена')!
		.trigger('click')
	await page.get('[role=switch]').trigger('click')
	await flushPromises()
	await page.get('aside .synthesize').trigger('click')
	expect(boxes().every((b) => b.element.checked)).toBe(true)
	const input = page.get('.plan input')
	expect(input.attributes('max')).toBe('21')
	await input.setValue(12)
	await boxes()[1].setValue(false)
	expect(input.attributes('max')).toBe('10')
	expect(page.get('.inline-row .primary').attributes('disabled')).toBeDefined()
	await input.setValue(1)
	mocks.call
		.mockResolvedValueOnce([{ slot: 1, id: 'Z', source: 'Другой' }])
		.mockResolvedValueOnce([])
	await page.get('.inline-row .primary').trigger('click')
	await flushPromises()
	expect(mocks.call).toHaveBeenCalledWith('lms.lms.laboratory.api.synthesize', {
		keys: [],
		selected_sources: ['Другой'],
		counts: [{ slot: 1, count: 1 }],
	})
	expect(page.find('.synthesis select').exists()).toBe(false)
	await page.get('.topic-heading button').trigger('click')
	await flushPromises()
	expect(page.get<HTMLSelectElement>('.synthesis select').element.value).toBe(
		'ФИПИ',
	)
	page.unmount()
})
