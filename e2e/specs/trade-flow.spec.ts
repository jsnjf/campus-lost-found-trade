import { test, expect, type Page } from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'

/**
 * 本地验收脚本（不入库），覆盖 docs/frontend-demo.md 的演示主线。
 *
 * 设计取舍：
 * - 有状态主线合并为**单条用例**，避免用例交错造成脏状态；
 * - 商品不写死名称，运行时从在售列表/待审草稿动态挑选，避免被人工操作占走后失效；
 * - 只读用例只断言结构，不依赖精确件数。
 * 前置：.local/trade-demo-accounts.json 存在；演示库为初始状态（reset-demo.sh）。
 */

// 仓库根 + 账号文件：由本文件位置推导（e2e/specs → e2e → 仓库根），不写死本机绝对路径。
// 账号由 scripts/seed_trade_demo.py 生成到 .local/，每人本机独立生成、不进 Git。
const ROOT = path.resolve(import.meta.dirname, '../..')
const ACCOUNT_FILE = process.env.E2E_ACCOUNT_FILE || path.join(ROOT, '.local/trade-demo-accounts.json')

type Account = { student_no: string; password: string; role: string }
const accounts: Account[] = JSON.parse(fs.readFileSync(ACCOUNT_FILE, 'utf8')).accounts

/** 8x8 纯色 PNG：草稿换图只要求后端能通过魔数校验，不需要真实照片。 */
const PIXEL_PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAgAAAAICAIAAABLbSncAAAAFElEQVR4nGOUqzjBgA0wYRUdtBIAFSEBbljO5/4AAAAASUVORK5CYII=',
  'base64',
)

function credential(role: 'buyer' | 'admin' | 'finder') {
  const hit = accounts.find((a) => a.role === role)
  if (!hit) throw new Error(`账号文件缺少角色：${role}`)
  return hit
}

/** Element Plus 的消息默认存活 3s，多条同类消息并存会让 .el-message--success 命中多个元素。 */
async function expectToast(page: Page, text: string) {
  await expect(page.locator('.el-message').filter({ hasText: text }).first()).toBeVisible({
    timeout: 10_000,
  })
}

async function login(page: Page, role: 'buyer' | 'admin' | 'finder') {
  const acc = credential(role)
  console.log(`[login] ${role} @ ${new Date().toISOString()}`)
  await page.goto('/#/login')
  // 切角色前清掉登录态，否则路由守卫会把 /login 重定向回业务页
  await page.evaluate(() => localStorage.clear())
  await page.reload()
  await page.getByPlaceholder('请输入学号 / 工号').fill(acc.student_no)
  await page.getByPlaceholder('请输入密码').fill(acc.password)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await page.waitForURL(/#\/(board|market|publish)/, { timeout: 20_000 })
  await page.waitForLoadState('networkidle')
  // 等「登录成功」提示自然消失，避免它与后续操作的成功提示同时存在
  await page
    .locator('.el-message')
    .first()
    .waitFor({ state: 'detached', timeout: 8_000 })
    .catch(() => undefined)
}

async function shot(page: Page, name: string) {
  // 路由切换、下拉收起、表格重排都有过渡动画；DOM 断言在动画期间就已通过，
  // 若立刻截图会拍下半透明中间态（状态列空白、下拉盖住表格），故先等动画结束。
  await page.waitForTimeout(600)
  await page.screenshot({ path: `shots/${name}.png`, fullPage: true })
}

async function confirmBox(page: Page, buttonText: string) {
  const box = page.locator('.el-message-box')
  await expect(box).toBeVisible()
  await box.getByRole('button', { name: buttonText }).click()
}

test('01 买家：市场列表与详情（只读）', async ({ page }) => {
  await login(page, 'buyer')
  await page.goto('/#/market')

  const cards = page.locator('.trade-product')
  await expect(cards.first()).toBeVisible({ timeout: 20_000 })
  await expect(page.getByText(/共 \d+ 件在售物品/)).toBeVisible()
  await expect(cards.first()).toContainText('¥')
  await expect(cards.first()).toContainText('拾物 #')
  await shot(page, '01-buyer-market')

  await cards.first().click()
  const detail = page.locator('.trade-detail')
  await expect(detail).toBeVisible()
  await expect(detail).toContainText('来源：拾物 #')
  await expect(detail).toContainText('交付负责人')
  await expect(detail).toContainText('审核上架')
  await shot(page, '02-buyer-detail')
})

/**
 * 只读：到期待转售拾物 + 延长认领期限入口。
 * 放在主线之前：此时库里仍有「公示期已过、尚未生成草稿」的拾物，延长按钮才可点。
 * 只打开弹窗截图，不提交——期限调整会真实改库并写审计，留给人工验收。
 */
test('02 管理员：到期待转售拾物与期限调整入口（只读）', async ({ page }) => {
  await login(page, 'admin')
  await page.goto('/#/trade-admin')
  await page.getByRole('tab', { name: '到期待转售拾物' }).click()

  const table = page.locator('.trade-table')
  await expect(table).toBeVisible()
  await expect(table).toContainText('认领截止')
  await shot(page, '14-admin-candidates')

  // 已进入交易处置的拾物不允许改期限（按钮禁用），这里挑一条仍可延长的
  const extendableRow = table
    .locator('tr')
    .filter({ has: page.getByRole('button', { name: '延长认领期限', disabled: false }) })
    .first()
  await expect(extendableRow).toBeVisible()
  await extendableRow.getByRole('button', { name: '延长认领期限' }).click()

  const dialog = page.locator('.el-dialog', { hasText: '延长认领期限' })
  await expect(dialog).toBeVisible()
  // 默认预填 15 天后的时间，管理员只需补原因
  await expect(dialog.locator('input')).not.toHaveValue('')
  await shot(page, '15-admin-deadline-dialog')
  await dialog.getByRole('button', { name: '取消' }).click()
  await expect(dialog).toBeHidden()
})

test('03 主线：预约 → 取消 → 审核上架 → 流转 → 异议（单条串行）', async ({ page }) => {
  test.setTimeout(240_000)

  // ---------- 买家：预约 ----------
  await login(page, 'buyer')
  await page.goto('/#/market')
  const firstCard = page.locator('.trade-product').first()
  await expect(firstCard).toBeVisible({ timeout: 20_000 })
  const reservedTitle = (await firstCard.locator('h2').innerText()).trim()
  console.log('[step] 预约目标:', reservedTitle)

  await firstCard.click()
  await expect(page.locator('.trade-detail')).toBeVisible()
  await page.getByRole('button', { name: '预约购买' }).click()
  await confirmBox(page, '确认预约')
  await expectToast(page, '预约成功')
  await page.waitForURL(/#\/trade-orders/)
  await page.waitForLoadState('networkidle')

  // ---------- 买家：取消 ----------
  const row = page.locator('.trade-row').first()
  await expect(row).toContainText('待线下交付')
  await expect(row).toContainText('商品 #')
  await shot(page, '03-buyer-orders-pending')

  // ---------- 买家：联系拾得者（P1-5）----------
  // 订单行只拿到 source_found_id，IM 会话按 found_id 建/复用；这里验证入口能真开会话。
  await row.getByRole('button', { name: '联系拾得者' }).click()
  const contact = page.locator('.el-dialog', { hasText: '拾物 #' })
  await expect(contact).toBeVisible()
  await expect(contact.locator('.chat-box')).toBeVisible()
  await shot(page, '03b-buyer-order-contact')
  await contact.locator('.el-dialog__headerbtn').click()
  await expect(contact).toBeHidden()

  await row.getByRole('button', { name: '取消订单' }).click()
  await confirmBox(page, '确认')
  await expectToast(page, '订单已取消')
  await expect(page.locator('.trade-row').first()).toContainText('已取消')
  await shot(page, '04-buyer-orders-canceled')

  await page.goto('/#/market')
  await expect(page.locator('.trade-product', { hasText: reservedTitle }).first()).toBeVisible({ timeout: 20_000 })

  // ---------- 管理员：审核上架 ----------
  await login(page, 'admin')
  await page.goto('/#/trade-admin')
  // 主线由「扫描到期拾物」驱动：拾物公示到期 → 生成待审草稿 → 审核 → 上架。
  // 不依赖 seed 预置草稿的状态：若上一轮或人工已把它提前上架，这一扫描会补出新草稿。
  await page.getByRole('button', { name: '扫描到期拾物' }).click()
  await expectToast(page, '份草稿')
  await page.getByRole('button', { name: '刷新' }).click()
  const table = page.locator('.trade-table')
  await expect(table).toBeVisible()
  await expect(table).toContainText('待审核')
  await shot(page, '05-admin-draft-list')

  const draftRow = table.locator('tr', { hasText: '待审核' }).first()
  await expect(draftRow).toBeVisible()
  const draftTitle = (await draftRow.locator('strong').first().innerText()).trim()
  console.log('[step] 待审草稿标题:', draftTitle)

  await draftRow.getByRole('button', { name: '编辑与审核' }).click()
  const dialog = page.locator('.el-dialog')
  await expect(dialog).toContainText('编辑交易草稿')
  await expect(dialog).toContainText('来源拾物 #')
  await shot(page, '06-admin-draft-dialog')

  // 换图入口：草稿才显示。后端是整组替换（不是追加），所以一次提交选中的全部图片。
  const uploadButton = dialog.getByRole('button', { name: '上传并替换' })
  await expect(uploadButton).toBeDisabled()
  await dialog.locator('input[type=file]').setInputFiles({
    name: 'replaced.png',
    mimeType: 'image/png',
    buffer: PIXEL_PNG,
  })
  await expect(uploadButton).toBeEnabled()
  await uploadButton.click()
  await expectToast(page, '图片已替换')
  await shot(page, '06b-admin-draft-images-replaced')

  await page.getByPlaceholder('例如 25.00').fill('19.90')
  await page
    .getByPlaceholder('填写实际核实的处置依据，不能仅以到期作为转售依据')
    .fill('本地自动化验收：虚构演示数据，核实物品仍在保管，按校园失物处置流程转售。')
  await page.getByText('已核实物品仍在保管，可以安排交付').click()
  await page.getByText('已核查公开图片和描述，适合对外展示').click()

  const approveBtn = page.getByRole('button', { name: '保存并审核上架' })
  await expect(approveBtn).toBeEnabled()
  await approveBtn.click()
  await expectToast(page, '审核通过')

  // 审核成功后对话框有淡出动画，遮罩会拦截后续点击，先等它彻底消失
  await expect(page.locator('.el-dialog')).toBeHidden({ timeout: 10_000 })
  await page.locator('.el-select', { has: page.locator('[aria-label="筛选商品状态"]') }).click()
  await page.getByRole('option', { name: '全部商品' }).click()
  // 回归守卫：'all' 哨兵值 + 中文 locale 生效后，筛选框必须显示「全部商品」；
  // 此前 value="" 会让它回退到 placeholder，界面上是一个英文 "Select" 的空框。
  await expect(page.locator('.el-select', { has: page.locator('[aria-label="筛选商品状态"]') })).toContainText('全部商品')
  const listed = page.locator('.trade-table tr', { hasText: draftTitle }).first()
  await expect(listed).toContainText('在售')
  await expect(listed).toContainText('¥ 19.90')
  await shot(page, '07-admin-approved')

  // ---------- 买家：市场可见 ----------
  await login(page, 'buyer')
  await page.goto('/#/market')
  const approved = page.locator('.trade-product', { hasText: draftTitle }).first()
  await expect(approved).toBeVisible({ timeout: 20_000 })
  await expect(approved).toContainText('¥ 19.90')
  await shot(page, '08-buyer-market-after-approve')

  // ---------- 拾得者：流转记录 ----------
  await login(page, 'finder')
  await page.goto('/#/trade-orders')
  await page.getByRole('tab', { name: '拾物流转记录' }).click()
  const area = page.locator('.trade-list-area')
  await expect(area.locator('.trade-row').first()).toBeVisible({ timeout: 20_000 })
  await expect(area).toContainText('拾物 #')
  await expect(area).toContainText('认领截止')
  await shot(page, '09-finder-history')

  // ---------- 买家：提归属异议 ----------
  await login(page, 'buyer')
  await page.goto('/#/market')
  const target = page.locator('.trade-product').filter({ hasNotText: draftTitle }).first()
  await expect(target).toBeVisible({ timeout: 20_000 })
  const targetTitle = (await target.locator('h2').innerText()).trim()
  console.log('[step] 异议目标:', targetTitle)

  await target.click()
  await expect(page.locator('.trade-detail')).toBeVisible()
  await page.getByRole('button', { name: '这是我的遗失物品' }).click()
  const prompt = page.locator('.el-message-box')
  await expect(prompt).toBeVisible()
  await prompt.locator('textarea').fill(`${targetTitle}，物品内侧有我自己贴的白色小标签，编号 07，可提供购买凭证。`)
  await prompt.getByRole('button', { name: '提交核验' }).click()
  await expectToast(page, '已提交')

  await page.goto('/#/trade-orders')
  await page.getByRole('tab', { name: '我的归属异议' }).click()
  await expect(page.locator('.trade-list-area')).toContainText('待核验')
  await shot(page, '10-buyer-review-pending')

  // ---------- 管理员：认定归属成立 ----------
  await login(page, 'admin')
  await page.goto('/#/trade-admin')

  // 异议提交后，涉事商品应被冻结为「归属核验中」（circulation_service.py:275）
  await page.locator('.el-select', { has: page.locator('[aria-label="筛选商品状态"]') }).click()
  await page.getByRole('option', { name: '归属核验中' }).click()
  await expect(page.locator('.trade-table')).toContainText('归属核验中')
  await shot(page, '11-admin-product-frozen')

  await page.getByRole('tab', { name: '归属异议' }).click()
  await shot(page, '12-admin-review-list')

  // 按商品名定位本条异议：列表里可能还残留其它待核验记录，用 .first() 会认错商品
  const reviewCard = page.locator('.trade-row', { hasText: targetTitle }).first()
  await expect(reviewCard).toContainText('待核验')
  await reviewCard.getByRole('button', { name: '认定归属成立' }).click()
  const box = page.locator('.el-message-box')
  await expect(box).toBeVisible()
  await box.locator('textarea').fill('自动化验收：凭证描述与实物特征一致，认定归属成立，停止未完成交易。')
  await box.getByRole('button', { name: '确认' }).click()
  await expectToast(page, '核验结果已保存')

  // 认定归属成立后商品转为「已下架」，等待管理员确认归还（circulation_service.py:308）
  await page.getByRole('tab', { name: '商品与草稿' }).click()
  await expect(page.locator('.el-message-box')).toBeHidden({ timeout: 10_000 })
  await page.locator('.el-select', { has: page.locator('[aria-label="筛选商品状态"]') }).click()
  await page.getByRole('option', { name: '已下架' }).click()
  const removedRow = page.locator('.trade-table tr', { hasText: targetTitle }).first()
  await expect(removedRow).toContainText('已下架')
  await shot(page, '13-admin-product-removed')
})
