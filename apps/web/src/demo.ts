/** Load a bundled synthetic fixture from `/demo` as a File for SDK uploads. */
export async function fetchDemoFile(path: string, filename: string): Promise<File> {
  const response = await fetch(path);
  if (!response.ok) {
    throw new Error(`Could not load bundled demo file ${filename} (HTTP ${response.status}).`);
  }
  const text = await response.text();
  if (!text.trim()) {
    throw new Error(`Bundled demo file ${filename} is empty.`);
  }
  return new File([text], filename, { type: "application/json" });
}
