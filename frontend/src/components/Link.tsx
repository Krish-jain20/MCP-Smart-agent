import type { ComponentProps } from "react";

import { go } from "../lib/route";

/** A real link, so that opening it in a new tab still works. */
export function Link({ href, onClick, ...rest }: ComponentProps<"a"> & { href: string }) {
  return (
    <a
      href={href}
      onClick={(event) => {
        onClick?.(event);
        if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey || event.button) return;
        event.preventDefault();
        go(href);
      }}
      {...rest}
    />
  );
}
