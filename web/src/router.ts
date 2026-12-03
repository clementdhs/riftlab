import { createRouter, createWebHistory } from 'vue-router'
import DashboardView from './views/DashboardView.vue'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'dashboard', component: DashboardView },
    { path: '/parties', name: 'history', component: () => import('./views/HistoryView.vue') },
    { path: '/parties/:id', name: 'match', component: () => import('./views/MatchView.vue'), props: true },
    { path: '/champions', name: 'champions', component: () => import('./views/ChampionsView.vue') },
    { path: '/analyses', name: 'ml', component: () => import('./views/MlView.vue') },
    { path: '/cle-api', name: 'settings', component: () => import('./views/SettingsView.vue') },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
  scrollBehavior: () => ({ top: 0 }),
})
