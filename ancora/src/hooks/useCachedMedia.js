import { useCallback, useEffect, useState } from "react";
import {
  cacheRemoteMedia,
  getCachedRemoteMedia,
} from "../utils/privateMediaStorage";

export default function useCachedMedia(src, category = "image", persistent = false) {
  const [cachedMedia, setCachedMedia] = useState({ source: "", uri: "" });

  useEffect(() => {
    let active = true;
    if (!src?.startsWith("https://")) return () => { active = false; };

    getCachedRemoteMedia(src, category, { persistent })
      .then((uri) => {
        if (active && uri) setCachedMedia({ source: src, uri });
      })
      .catch((error) => {
        console.warn("Não foi possível ler a mídia do armazenamento privado:", error);
      });
    return () => {
      active = false;
    };
  }, [category, persistent, src]);

  const cacheCurrentMedia = useCallback(async () => {
    if (!src?.startsWith("https://")) return null;
    try {
      const uri = await cacheRemoteMedia(src, category, { persistent });
      if (uri) setCachedMedia({ source: src, uri });
      return uri;
    } catch (error) {
      console.warn("Não foi possível guardar a mídia no armazenamento privado:", error);
      return null;
    }
  }, [category, persistent, src]);

  return {
    imageSrc: cachedMedia.source === src ? cachedMedia.uri : src,
    cacheCurrentMedia,
  };
}
