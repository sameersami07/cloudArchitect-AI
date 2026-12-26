import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'
const base=process.env.GITHUB_ACTIONS==='true'?`/${process.env.GITHUB_REPOSITORY.split('/')[1]}/`:'/'
export default defineConfig({base,plugins:[react(),tailwind()],server:{proxy:{'/api':'http://127.0.0.1:8000'}},preview:{proxy:{'/api':'http://127.0.0.1:8000'}}})
