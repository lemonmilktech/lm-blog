import { defineConfig } from 'astro/config';

export default defineConfig({
  site: 'https://lm-blog.pages.dev',
  output: 'static',
  build: {
    inlineStylesheets: 'auto',
  },
  image: {
    service: {
      entrypoint: 'astro/assets/services/sharp',
    },
  },
});
