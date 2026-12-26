const LONGEST_SIDE = 2048; // enough for handwriting, and quick to send

/** Makes a picture small and turns it into a JPEG. That also removes what a camera adds, such as the place. */
export async function smallPhoto(file: Blob): Promise<Blob> {
  const picture = await createImageBitmap(file, { imageOrientation: "from-image" }).catch(() => {
    throw new Error("Your browser can't open that picture. Choose a JPEG or PNG.");
  });
  const scale = Math.min(1, LONGEST_SIDE / Math.max(picture.width, picture.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(picture.width * scale));
  canvas.height = Math.max(1, Math.round(picture.height * scale));
  const paper = canvas.getContext("2d")!;
  paper.fillStyle = "white"; // a see-through background would turn black
  paper.fillRect(0, 0, canvas.width, canvas.height);
  paper.drawImage(picture, 0, 0, canvas.width, canvas.height);
  picture.close();
  return new Promise((resolve, reject) =>
    canvas.toBlob((small) => (small ? resolve(small) : reject(new Error("That picture could not be read."))), "image/jpeg", 0.85),
  );
}
