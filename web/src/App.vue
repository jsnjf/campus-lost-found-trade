<template>
  <!-- ElConfigProvider 提供全局中文语言包：
       此前未配置 locale，Element Plus 走英文默认值——分页器（Total / Go to / per page）、
       日期选择器，以及 el-select 无值时的 placeholder（"Select"）都会显示英文。
       注意：ElMessageBox / ElMessage 属 JS 调用，不读这里的 locale，
       各调用点均已显式传 confirmButtonText / cancelButtonText。 -->
  <ElConfigProvider :locale="zhCn">
    <RouterView />
  </ElConfigProvider>
</template>

<script setup lang="ts">
import zhCn from 'element-plus/es/locale/lang/zh-cn'
</script>
