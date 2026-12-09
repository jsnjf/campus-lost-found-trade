<template>
  <div class="lf-container trade-page">
    <header class="trade-heading"><div><h1>我的交易</h1><p>查看购买、交付和拾物后续的处理进度。</p></div><el-button @click="router.push('/market')">逛逛市场</el-button></header>
    <el-tabs v-model="tab" @tab-change="page = 1; load()">
      <el-tab-pane label="我的订单" name="orders" /><el-tab-pane label="拾物流转记录" name="history" /><el-tab-pane label="我的归属异议" name="reviews" />
    </el-tabs>
    <div class="trade-toolbar"><span class="lf-muted">{{ tab === 'orders' ? '买家收到实物后确认完成；冻结中的订单暂时不能完成。' : '状态以管理员核实及系统处理结果为准。' }}</span><el-button :loading="loading" @click="load">刷新</el-button></div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <div v-loading="loading" class="trade-list-area">
      <template v-if="tab === 'orders'">
        <article v-for="order in orders" :key="order.id" class="trade-row lf-card">
          <div><div class="trade-meta"><span>订单 #{{ order.id }}</span><el-tag>{{ orderLabels[order.status] }}</el-tag><span>{{ order.buyer_id === auth.userId ? '我买到的' : '我负责交付的' }}</span></div>
            <h2>商品 #{{ order.product_id }} <span class="trade-price">¥ {{ order.price }}</span></h2><p class="lf-muted">{{ tradeDate(order.created_at) }} · 买家 #{{ order.buyer_id }} / 交付负责人 #{{ order.seller_id }}</p></div>
          <div class="trade-actions"><el-button @click="detail(order.product_id)">查看物品</el-button>
            <el-button v-if="order.buyer_id === auth.userId && order.source_found_id" @click="contact(order)">联系拾得者</el-button>
            <el-button v-if="order.status === 'pending'" :disabled="busy" @click="act(order, 'cancel')">取消订单</el-button>
            <el-button v-if="order.status === 'pending' && order.buyer_id === auth.userId" type="primary" :disabled="busy" @click="act(order, 'complete')">确认收到物品</el-button></div>
        </article>
      </template>
      <template v-else-if="tab === 'history'">
        <article v-for="record in history" :key="record.item.id" class="trade-row lf-card">
          <div><div class="trade-meta"><span>拾物 #{{ record.item.id }}</span><el-tag>{{ productLabels[record.circulation.stage] || record.circulation.stage }}</el-tag></div>
            <h2>{{ record.item.category_name }}</h2><p>{{ record.item.description }}</p><p class="lf-muted">认领截止：{{ tradeDate(record.circulation.claim_deadline_at) }}</p>
            <p v-if="record.circulation.product_id" class="lf-muted">已关联商品 #{{ record.circulation.product_id }}，保留原拾物来源。</p></div>
          <el-button v-if="record.circulation.product_id && ['on_sale', 'reserved', 'sold', 'frozen'].includes(record.circulation.stage)" @click="detail(record.circulation.product_id)">查看交易物品</el-button>
        </article>
      </template>
      <template v-else>
        <article v-for="review in reviews" :key="review.id" class="trade-row lf-card"><div><div class="trade-meta"><span>商品 #{{ review.product_id }}</span><el-tag>{{ reviewLabels[review.status] }}</el-tag></div><p>{{ review.evidence }}</p><p class="lf-muted">处理意见：{{ review.resolution || '管理员核验后会在这里更新结果。' }}</p></div></article>
      </template>
      <el-empty v-if="!loading && !total && !error" :description="tab === 'orders' ? '还没有订单，去市场看看吧' : '暂无相关记录'" />
    </div>
    <el-pagination v-if="total > 12" v-model:current-page="page" :page-size="12" :total="total" layout="prev, pager, next" @current-change="load" />

    <!-- 联系拾得者：IM 只按 found_id / match_id 建会话，订单页通过 source_found_id 复用拾物会话 -->
    <ContactDialog v-model="contactVisible" :found-id="contactFoundId" />
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { tradeApi, tradeDate, orderLabels, productLabels, reviewLabels, type TradeOrder, type FoundHistory, type OwnershipReview } from '@/api/trade'
import ContactDialog from '@/views/ContactDialog.vue'
import { useAuthStore } from '@/stores/auth'
const auth = useAuthStore()
const router = useRouter()
const tab = ref('orders')
const page = ref(1)
const total = ref(0)
const orders = ref<TradeOrder[]>([])
const history = ref<FoundHistory[]>([])
const reviews = ref<OwnershipReview[]>([])
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const contactVisible = ref(false)
const contactFoundId = ref<number | null>(null)
function detail(id: number) { void router.push({ path: '/market', query: { product: id } }) }
/** 只对买家开放：拾物会话的发起方固定记为失主侧，交付负责人自己发起会变成自聊。 */
function contact(order: TradeOrder) {
  contactFoundId.value = order.source_found_id ?? null
  contactVisible.value = true
}
async function load() {
  loading.value = true
  error.value = ''
  try {
    if (tab.value === 'orders') { const result = await tradeApi.orders(page.value); orders.value = result.items; total.value = result.total }
    else if (tab.value === 'history') { const result = await tradeApi.history(page.value); history.value = result.items; total.value = result.total }
    else { const result = await tradeApi.reviews(false, page.value); reviews.value = result.items; total.value = result.total }
  } catch { error.value = '记录加载失败，请点击刷新重试。' }
  finally { loading.value = false }
}
async function act(order: TradeOrder, action: 'cancel' | 'complete') {
  try { await ElMessageBox.confirm(action === 'complete' ? '请确认已经线下收到并核对物品，完成后不能直接撤销。' : '取消后将释放预约，确定继续吗？', action === 'complete' ? '确认交付完成' : '取消订单', { confirmButtonText: '确认', cancelButtonText: '返回' }) }
  catch { return }
  busy.value = true
  try { await tradeApi.orderAction(order.id, action); ElMessage.success(action === 'complete' ? '交易已完成' : '订单已取消') }
  catch { error.value = '操作未完成，请根据提示核对当前物品状态。' }
  finally { busy.value = false; await load() }
}
onMounted(load)
</script>
