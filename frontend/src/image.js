// Shrink big phone photos before upload (saves data). Falls back to the original file if the browser cannot.
export async function prepareImage(file, maxSide = 1024) {
  try {
    const bmp = await createImageBitmap(file);
    const scale = Math.min(1, maxSide / Math.max(bmp.width, bmp.height));
    if (scale === 1 && file.size < 1.5 * 1024 * 1024) return file;
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bmp.width * scale);
    canvas.height = Math.round(bmp.height * scale);
    canvas.getContext("2d").drawImage(bmp, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise((r) => canvas.toBlob(r, "image/jpeg", 0.9));
    return blob ? new File([blob], "leaf.jpg", { type: "image/jpeg" }) : file;
  } catch {
    return file;
  }
}
