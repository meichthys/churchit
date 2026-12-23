<template>
	<!-- One of the small drawings that the app and the website share: gray lines, and one part in the accent. -->
	<!-- eslint-disable-next-line vue/no-v-html -->
	<div aria-hidden="true" v-html="files[`${folder}/${name}.svg`]" />
</template>

<script lang="ts">
const folder = "../../../churchit/public/drawings";
const files = import.meta.glob<string>(
	"../../../churchit/public/drawings/*.svg",
	{ query: "?raw", import: "default", eager: true },
);

export type DrawingName =
	| "basin"
	| "bell"
	| "bible"
	| "bread"
	| "bulletin"
	| "calendar"
	| "care"
	| "church"
	| "cloud"
	| "directory"
	| "done"
	| "door"
	| "folder"
	| "memory"
	| "offering"
	| "pass"
	| "people"
	| "prayer"
	| "search"
	| "signpost"
	| "statement";
</script>

<script setup lang="ts">
defineProps<{ name: DrawingName }>();
</script>
