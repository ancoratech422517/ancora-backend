const UPLOAD_SEGMENT = "/image/upload/";
const OPTIMIZATION_TOKEN = /(?:^|,)(?:f_auto|q_auto|w_\d+|c_limit)(?:,|$)/;

export default function optimizedCloudinaryImageUrl(value, requestedWidth = 800) {
  if (typeof value !== "string" || !value.trim()) return value;

  const imageUrl = value.trim();
  let parsedUrl;
  try {
    parsedUrl = new URL(imageUrl);
  } catch {
    return imageUrl;
  }

  if (
    parsedUrl.protocol !== "https:"
    || !parsedUrl.hostname.toLowerCase().endsWith(".cloudinary.com")
  ) {
    return imageUrl;
  }

  const markerIndex = imageUrl.indexOf(UPLOAD_SEGMENT);
  if (markerIndex < 0) return imageUrl;

  const tailStart = markerIndex + UPLOAD_SEGMENT.length;
  const tail = imageUrl.slice(tailStart);
  const pathParts = tail.split("/");
  const transformationParts = [];
  for (const part of pathParts.slice(0, 4)) {
    if (/^v\d+$/.test(part)) break;
    if (OPTIMIZATION_TOKEN.test(part)) transformationParts.push(part);
    else break;
  }
  if (transformationParts.length) return imageUrl;

  const width = Math.min(1600, Math.max(320, Math.round(Number(requestedWidth) || 800)));
  const transformations = "w_" + width + ",c_limit/q_auto/f_auto";
  return imageUrl.slice(0, tailStart) + transformations + "/" + tail;
}
