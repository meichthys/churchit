<template>
	<PageHead
		:crumbs="[
			{ label: __('Giving') },
			{ label: __('Giving Statements'), route: '/statements' },
			{ label: statement.data?.title || '' },
		]"
		back="/statements"
	>
		<template #actions>
			<Button
				variant="solid"
				icon-left="lucide-printer"
				:label="__('Print')"
				:disabled="!statement.data"
				@click="print"
			/>
		</template>
		<template #mobile>
			<Button
				variant="ghost"
				size="lg"
				icon="lucide-printer"
				class="min-h-11 min-w-11"
				:label="__('Print')"
				:disabled="!statement.data"
				@click="print"
			/>
		</template>
	</PageHead>
	<PageBody>
		<LoadState :resource="statement" v-slot="{ data }">
			<!-- eslint-disable-next-line vue/no-v-html -->
			<div
				class="giving-statement rounded-lg border border-outline-gray-1 bg-surface-elevation-1 p-5 md:p-10"
				v-html="data.html"
			/>
		</LoadState>
	</PageBody>
	<!-- The printed copy: a page of its own under <body>, so the menu and the scroll area stay off the paper. -->
	<Teleport to="body">
		<!-- eslint-disable-next-line vue/no-v-html -->
		<div
			v-if="statement.data"
			class="giving-statement statement-print"
			v-html="statement.data.html"
		/>
	</Teleport>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { useRoute } from "vue-router";

import { useRead } from "@/api";
import LoadState from "@/components/LoadState.vue";
import PageBody from "@/components/PageBody.vue";
import PageHead from "@/components/PageHead.vue";
import { useLiveRefresh } from "@/realtime";
import { __ } from "@/translate";

import type { StatementSheet } from "./types";

const route = useRoute();

const statement = useRead<StatementSheet, { name: string }>(
	"giving.get_statement",
	{
		params: () => ({ name: String(route.params.name) }),
		refetch: true,
	},
);

useLiveRefresh([], () => statement.reload());

function print() {
	window.print();
}
</script>

<style>
/* The statement body is churchit/templates/includes/giving_statement_body.html, the same as the Contribution
   Statement print format. */
.giving-statement {
	--statement-ink: var(--ink-gray-9);
	--statement-muted: var(--ink-gray-6);
	--statement-rule: var(--outline-gray-2);
	color: var(--statement-ink);
}
.giving-statement .statement-head {
	display: flex;
	flex-wrap: wrap;
	justify-content: space-between;
	align-items: flex-start;
	gap: 1.5rem;
	border-bottom: 2px solid currentColor;
	padding-bottom: 0.75rem;
}
.giving-statement .church-name {
	font-size: 1.25rem;
	font-weight: 700;
}
.giving-statement .church-address,
.giving-statement .church-tax,
.giving-statement .period {
	color: var(--statement-muted);
	font-size: 0.875rem;
	white-space: pre-line;
}
.giving-statement .statement-label {
	text-align: end;
}
.giving-statement .doc-title {
	font-weight: 700;
	text-transform: uppercase;
	letter-spacing: 0.05em;
}
.giving-statement .addressed-to {
	margin: 1.25rem 0;
}
.giving-statement .donor {
	font-size: 1.125rem;
	font-weight: 700;
}
.giving-statement .muted {
	color: var(--statement-muted);
	font-size: 0.8rem;
	text-transform: uppercase;
	letter-spacing: 0.04em;
}
.giving-statement table.lines {
	width: 100%;
	border-collapse: collapse;
	margin-top: 0.5rem;
}
.giving-statement table.lines th {
	text-align: start;
	font-size: 0.75rem;
	text-transform: uppercase;
	letter-spacing: 0.04em;
	color: var(--statement-muted);
	border-bottom: 1px solid var(--statement-rule);
	padding: 0.5rem 0.25rem;
}
.giving-statement table.lines td {
	padding: 0.45rem 0.25rem;
	border-bottom: 1px solid var(--statement-rule);
}
.giving-statement table.lines .num,
.giving-statement table.lines .gift-description {
	text-align: end;
}
.giving-statement table.lines td:first-child,
.giving-statement table.lines .num {
	white-space: nowrap;
}
.giving-statement table.lines .gift-description {
	white-space: pre-line;
}
.giving-statement table.lines tfoot td {
	border-top: 2px solid currentColor;
	border-bottom: none;
	font-weight: 700;
	padding-top: 0.6rem;
}
.giving-statement .acknowledgment {
	margin-top: 1.5rem;
	padding-top: 0.75rem;
	border-top: 1px solid var(--statement-rule);
	font-size: 0.875rem;
	color: var(--statement-muted);
}

.statement-print {
	display: none;
}
@media print {
	/* Only while a statement is open: this style stays loaded after the member leaves the page. */
	html:has(body > .statement-print),
	body:has(> .statement-print) {
		height: auto;
		background: none;
	}
	body:has(> .statement-print) > :not(.statement-print) {
		display: none !important;
	}
	.statement-print {
		display: block;
		--statement-ink: #000;
		--statement-muted: #555;
		--statement-rule: #ccc;
	}
}
</style>
