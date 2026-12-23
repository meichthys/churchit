/** Each reads its part of the open page again. useLiveRefresh() in realtime.ts keeps them. */
export const readers = new Set<() => unknown>();

let failedReads = 0;

/** useRead() in api.ts counts its failures here: a reload that fails resolves all the same, and the page
 * keeps its old data. */
export function countFailedRead(): void {
	failedReads += 1;
}

/** Read the data of the open page again. False when a part of it did not load. */
export async function readAgain(): Promise<boolean> {
	const failedBefore = failedReads;
	await Promise.allSettled([...readers].map((read) => read()));
	return failedReads === failedBefore;
}
