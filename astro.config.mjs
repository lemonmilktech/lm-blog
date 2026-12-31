import { defineConfig } from 'astro/config';

export default defineConfig({
  site: 'https://lm-blog-34i.pages.dev',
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
