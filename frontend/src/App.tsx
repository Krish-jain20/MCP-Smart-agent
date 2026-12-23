import { useEffect, useRef, useState } from "react";

import { Link } from "./components/Link";
import { Page } from "./components/Page";
import { Shell } from "./components/Shell";
import { go, usePath } from "./lib/route";
import { Cook } from "./pages/Cook";
import { Family } from "./pages/Family";
import { Landing } from "./pages/Landing";
import { Pantry } from "./pages/Pantry";
import { Recipe } from "./pages/Recipe";
import { Recipes } from "./pages/Recipes";
import { Shopping } from "./pages/Shopping";

const NAMES: Record<string, string> = {
  "/": "Know what to cook tonight",
  "/cook": "Cook",
  "/recipes": "Recipes",
  "/pantry": "Pantry",
  "/shopping": "Shopping",
  "/family": "Family",
};

export function App() {
  return (
    <Shell>
      <Screens />
    </Shell>
  );
}

function Screens() {
  const path = usePath();
  const [asked, setAsked] = useState<{ text: string; id: number } | null>(null);
  // Cook stays in the background once opened, so that the chat and a running request are not lost.
  const opened = useRef(false);
  const cooking = path === "/cook";
  opened.current ||= cooking;

  useEffect(() => {
    document.title = `${NAMES[path] ?? "Recipe"} · SousChef`;
  }, [path]);

  const recipe = /^\/recipes\/(\d+)$/.exec(path)?.[1];
  return (
    <>
      {opened.current && (
        <div hidden={!cooking}>
          <Cook active={cooking} asked={asked} />
        </div>
      )}
      {path === "/" && <Landing />}
      {path === "/recipes" && <Recipes />}
      {recipe && (
        <Recipe
          key={recipe}
          id={Number(recipe)}
          onCook={(text) => {
            setAsked({ text, id: Date.now() });
            go("/cook");
          }}
        />
      )}
      {path === "/pantry" && <Pantry />}
      {path === "/shopping" && <Shopping />}
      {path === "/family" && <Family />}
      {!(path in NAMES) && !recipe && (
        <Page wall="peacock" title="Nothing here" panel={null}>
          <p>This page does not exist.</p>
          <Link href="/cook" className="button-main mt-4">
            Go to Cook
          </Link>
        </Page>
      )}
    </>
  );
}
