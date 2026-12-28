import { render } from "@testing-library/react";
import { expect, it } from "vitest";
import { LiniaCen, Pierscien, Porownanie, Udzial } from "./Wskazniki";

it("brak próby i pojedyncza świeca nie tworzą wykresu", () => {
  const { container } = render(
    <>
      <Pierscien ile={0} razem={0} />
      <Udzial ile={0} razem={0} />
      <LiniaCen ceny={[1]} />
    </>,
  );
  expect(container.childElementCount).toBe(0);
});

it("stała cena ma poziomą linię, a nie nieskończoną skalę", () => {
  const { container } = render(<LiniaCen ceny={[7, 7, 7]} />);
  const punkty = container
    .querySelector("polyline")
    ?.getAttribute("points")
    ?.split(" ")
    .map((p) => Number(p.split(",")[1]));
  expect(punkty).toEqual([24, 24, 24]);
});

it("zwroty z różnym znakiem korzystają z jednej skali po obu stronach zera", () => {
  const { container } = render(
    <Porownanie
      wiersze={[
        { nazwa: "Strategia", liczba: -0.1, tekst: "−10%" },
        { nazwa: "Kup i trzymaj", liczba: 0.2, tekst: "20%" },
      ]}
    />,
  );
  const paski = Array.from(container.querySelectorAll<HTMLElement>(".wynik-pas > span"));
  expect(paski.map((el) => [el.style.marginLeft, el.style.width])).toEqual([
    ["25%", "25%"],
    ["50%", "50%"],
  ]);
  expect(container.textContent).toContain("−10%");
});

it("dwa zera zachowują etykiety i zerowe długości", () => {
  const { container } = render(
    <Porownanie wiersze={["OKX", "Bybit"].map((nazwa) => ({ nazwa, liczba: 0, tekst: "0" }))} />,
  );
  expect(
    Array.from(container.querySelectorAll<HTMLElement>(".wynik-pas > span")).map(
      (el) => el.style.width,
    ),
  ).toEqual(["0%", "0%"]);
  expect(container.textContent).toContain("Bybit0");
});
