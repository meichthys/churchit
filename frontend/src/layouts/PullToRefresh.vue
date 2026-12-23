<template>
	<!-- Pull a phone page down by its top, like the rope of a church bell, and it reads its data again. The
	     bell lies over the page, so nothing moves under a thumb. -->
	<div ref="root" class="sticky top-0 z-10 h-0" role="status">
		<span
			class="absolute -top-12 start-1/2 -ms-[22px] flex size-11 items-center justify-center rounded-full border border-outline-gray-1 bg-surface-elevation-2 text-ink-gray-6 shadow-md"
			:class="{
				'transition-[transform,opacity] duration-200': !isPulling,
			}"
			:style="{
				transform: `translateY(${pull}px)`,
				opacity: Math.min(1, pull / 24),
			}"
			aria-hidden="true"
		>
			<svg
				viewBox="0 0 48 48"
				class="size-7"
				fill="none"
				stroke="currentColor"
				stroke-width="3.2"
				stroke-linecap="round"
				stroke-linejoin="round"
			>
				<path d="M15 6h18" />
				<g transform="translate(24 6)">
					<g
						:class="{ 'is-ringing': isRinging }"
						:style="{
							transform: `rotate(${(pull / READY) * 16}deg)`,
						}"
					>
						<path
							d="M0 0v5M0 5c-7.5 0-10.5 5.5-10.5 12 0 6.5-2 9.5-5 12h31c-3-2.5-5-5.5-5-12C10.5 10.5 7.5 5 0 5Z"
						/>
						<path
							class="clapper"
							fill="var(--accent)"
							stroke="var(--accent)"
							d="M-4 33.5h8a4 4 0 0 1-8 0Z"
						/>
					</g>
				</g>
			</svg>
		</span>
		<span class="sr-only">{{ isRinging ? __("Loading") : "" }}</span>
	</div>
</template>

<script setup lang="ts">
import { toast } from "frappe-ui";
import { onMounted, ref, useTemplateRef } from "vue";

import { readAgain, readers } from "@/readAgain";
import { __ } from "@/translate";

/** The bell rings when the finger lets go this far down, in px. It follows at half the speed of the finger. */
const READY = 64;
/** A finger that moved less than this, in px, can still turn into a scroll or a swipe. */
const UNDECIDED = 6;
/** The bell rings for at least this long, in ms, so that a fast answer does not make it flash. */
const SHORTEST = 900;
/** And for at most this long, in ms, when no answer comes. */
const LONGEST = 10_000;
/** A finger in one of these moves its text. */
const TEXT = "input, textarea, select, [contenteditable]";

const root = useTemplateRef<HTMLElement>("root");
const pull = ref(0);
const isPulling = ref(false);
const isRinging = ref(false);
/** Where the finger came down. Copied, because Safari on an iPhone can move the Touch itself. */
let start: { x: number; y: number } | null = null;

onMounted(() => {
	const page = root.value!.parentElement!;
	page.addEventListener("touchstart", begin, { passive: true });
	// Not passive: a pull keeps the browser from scrolling or bouncing the page.
	page.addEventListener("touchmove", move, { passive: false });
});

function begin(event: TouchEvent) {
	const page = event.currentTarget as HTMLElement;
	const touched = event.target as Element;
	const canPull =
		page.scrollTop <= 0 &&
		event.touches.length === 1 &&
		!isRinging.value &&
		readers.size > 0 &&
		!touched.closest(TEXT);
	start = canPull
		? { x: event.touches[0].clientX, y: event.touches[0].clientY }
		: null;
	// Not on the page: a touched element that leaves it during a pull, such as the gray lines of a first
	// load, is the only one that still hears the finger lift.
	touched.addEventListener("touchend", letGo);
	touched.addEventListener("touchcancel", letGo);
}

function move(event: TouchEvent) {
	if (!start) return;
	const down = event.touches[0].clientY - start.y;
	const across = Math.abs(event.touches[0].clientX - start.x);
	if (!isPulling.value) {
		if (Math.max(Math.abs(down), across) < UNDECIDED) return;
		// Only a finger that goes down pulls.
		if (down <= across) {
			start = null;
			return;
		}
		isPulling.value = true;
	}
	if (event.cancelable) event.preventDefault();
	pull.value = Math.min(Math.max(down / 2, 0), READY * 1.25);
}

async function letGo() {
	start = null;
	if (!isPulling.value) return;
	isPulling.value = false;
	if (pull.value >= READY) await ring();
	pull.value = 0;
}

async function ring() {
	if (!navigator.onLine) {
		toast.error(__("You're offline"));
		return;
	}
	isRinging.value = true;
	pull.value = READY;
	const [isRead] = await Promise.all([
		Promise.race([readAgain(), wait(LONGEST)]),
		wait(SHORTEST),
	]);
	isRinging.value = false;
	if (!isRead) toast.error(__("This did not load"));
}

const wait = (ms: number) =>
	new Promise<void>((resolve) => setTimeout(resolve, ms));
</script>

<style scoped>
.is-ringing {
	animation: ring 0.9s ease-in-out infinite;
}
/* The clapper falls behind the bell. */
.is-ringing .clapper {
	animation: clap 0.9s ease-in-out infinite;
}

@keyframes ring {
	0%,
	100% {
		transform: rotate(16deg);
	}
	50% {
		transform: rotate(-16deg);
	}
}
@keyframes clap {
	0%,
	100% {
		transform: translateX(-4px);
	}
	50% {
		transform: translateX(4px);
	}
}

@media (prefers-reduced-motion: reduce) {
	.is-ringing,
	.is-ringing .clapper {
		animation: none;
	}
}
</style>
