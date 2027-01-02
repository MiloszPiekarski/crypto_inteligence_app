import { render } from "@testing-library/react";
import { expect, it } from "vitest";
import { Zdania } from "./Zdania";

it("zachowuje tekst, znaki, odstępy i traktuje treść jak zwykły tekst", () => {
  const tekst = "BTC −2,75%.  ETH +3.1%?\nŹródło <img> i 0%.";
  const { container } = render(<Zdania tekst={tekst} />);
  expect(container.textContent).toBe(tekst);
  expect(container.querySelector("img")).toBeNull();
  expect(container.querySelectorAll(".zdania > span")).toHaveLength(3);
  expect([...container.querySelectorAll("b")].map((n) => n.textContent)).toEqual([
    "−2,75%",
    "+3.1%",
    "0%",
  ]);
});
