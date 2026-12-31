import { defineCollection, z } from 'astro:content';
import { glob } from 'astro/loaders';

const posts = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/posts' }),
  schema: ({ image }) =>
    z.object({
      postNumber: z.string(),
      title: z.string(),
      description: z.string(),
      pubDate: z.coerce.date(),
      updatedDate: z.coerce.date().optional(),
      devices: z.array(z.string()).default([]),
      thumbnail: image().optional(),
      coverImage: image().optional(),
      ogImage: z.string().optional(),
    }),
});

export const collections = { posts };
