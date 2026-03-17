from __future__ import annotations

import csv
import random
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List

from selenium import webdriver
from selenium.common.exceptions import NoSuchElementException, TimeoutException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager

BASE_URL = "https://esaj.tjsp.jus.br/cjsg/consultaCompleta.do?f=1"

SEARCH_TERMS = [
    "marica",
    "lesbica",
    "viado"
]

@dataclass
class DecisionRecord:
    numero_processo: str
    classe_assunto: str
    relator: str
    orgao_julgador: str
    data_julgamento: str
    data_publicacao: str
    ementa: str
    pdf_url: str
    termo_busca: str

class TJSPScraper:
    def __init__(self, *, headless: bool = False, wait_time: int = 20) -> None:
        self.driver = self._setup_driver(headless)
        self.wait = WebDriverWait(self.driver, wait_time)


    @staticmethod
    def _setup_driver(headless: bool) -> webdriver.Chrome:
        options = Options()
        if headless:
            options.add_argument("--headless=new")
        options.add_argument("--window-size=1920,1080")
        options.add_argument("--disable-blink-features=AutomationControlled")
        service = Service(ChromeDriverManager().install())
        return webdriver.Chrome(service=service, options=options)


    def run(self, output_path: Path | str, terms: List[str] | None = None) -> None:
        output_path = Path(output_path)
        terms = terms or SEARCH_TERMS

        try:
            for idx, term in enumerate(terms, 1):
                print(f"[INFO] ({idx}/{len(terms)}) Buscando termo: {term!r}")
                term_records = self._process_term(term)

                if term_records:
                    self._append_csv(output_path, term_records)
                    print(f"   ↳ {len(term_records)} registros gravados.")
                else:
                    print("   ↳ nenhum registro ou timeout.")

                time.sleep(random.uniform(1, 3))
        finally:
            self.driver.quit()
            self.driver.quit()


    def _process_term(self, term: str) -> List[DecisionRecord]:
        d = self.driver
        d.get(BASE_URL)

        search_input = self.wait.until(
            EC.presence_of_element_located((By.ID, "iddados.buscaInteiroTeor"))
        )
        query = f'"{term}" e "dano moral"'
        search_input.clear()
        for ch in query:
            search_input.send_keys(ch)
            time.sleep(random.uniform(0.1, 0.2))

        sinonimo_cb = d.find_element(By.ID, "checkBoxSinonimos")
        if sinonimo_cb.is_selected():
            sinonimo_cb.click()
            time.sleep(0.2)

        time.sleep(1)
        submit_btn = self.wait.until(EC.element_to_be_clickable((By.ID, "pbSubmit")))
        d.execute_script("arguments[0].scrollIntoView({block:'center'});", submit_btn)
        d.execute_script("arguments[0].click();", submit_btn)

        try:
            self.wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "tr.ementaClass2"))
            )
        except TimeoutException:
            print(f"[WARN] Timeout sem resultados para termo: {term!r}.")
            return []

        records: list[DecisionRecord] = []
        while True:
            records.extend(self._parse_results_page(term))
            if not self._next_page():
                break
        return records

    def _parse_results_page(self, term: str) -> List[DecisionRecord]:
        rows = self.driver.find_elements(By.CSS_SELECTOR, "tr")
        records: list[DecisionRecord] = []
        current = {
            "numero_processo": "",
            "classe_assunto": "",
            "relator": "",
            "orgao_julgador": "",
            "data_julgamento": "",
            "data_publicacao": "",
            "ementa": "",
            "pdf_url": "",
        }

        for row in rows:
            link = row.find_elements(By.CSS_SELECTOR, "a.esajLinkLogin.downloadEmenta")
            if link:
                a = link[0]
                current["numero_processo"] = a.text.strip()
                cdacordao = a.get_attribute("cdacordao")
                cdforo = a.get_attribute("cdforo")
                current["pdf_url"] = (
                    f"https://esaj.tjsp.jus.br/cjsg/getArquivo.do?cdAcordao={cdacordao}&cdForo={cdforo}"
                    if cdacordao and cdforo else ""
                )
                continue

            strongs = row.find_elements(By.TAG_NAME, "strong")
            if not strongs:
                continue

            label = strongs[0].text.strip().rstrip(":")
            value = row.text.replace(strongs[0].text, "").strip()

            match label:
                case "Classe/Assunto":
                    current["classe_assunto"] = value
                case "Relator(a)":
                    current["relator"] = value
                case "Órgão julgador":
                    current["orgao_julgador"] = value
                case "Data do julgamento":
                    current["data_julgamento"] = value
                case "Data de publicação":
                    current["data_publicacao"] = value
                case "Ementa":
                    try:
                        toggle = row.find_element(By.CSS_SELECTOR, "img.mostrarOcultarEmenta")
                        self.driver.execute_script("arguments[0].click();", toggle)
                        time.sleep(0.15)
                    except NoSuchElementException:
                        pass
                    divs = row.find_elements(By.TAG_NAME, "div")
                    current["ementa"] = " ".join(d.text for d in divs).replace("Ementa: ", "").strip()
                    records.append(DecisionRecord(**current, termo_busca=term))
                    current = {k: "" for k in current}
        return records

    def _next_page(self) -> bool:
        try:
            next_link = self.wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "a[title='Próxima página']"))
            )
            self.driver.execute_script("arguments[0].click();", next_link)
            self.wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "tr.ementaClass2"))
            )
            return True
        except (NoSuchElementException, TimeoutException):
            return False


    @staticmethod
    def _append_csv(path: Path, records: List[DecisionRecord]) -> None:
        mode = "a" if path.exists() else "w"
        with path.open(mode, newline="", encoding="utf-8") as fp:
            writer = csv.DictWriter(
                fp,
                fieldnames=[
                    "numero_processo",
                    "classe_assunto",
                    "relator",
                    "orgao_julgador",
                    "data_julgamento",
                    "data_publicacao",
                    "ementa",
                    "pdf_url",
                    "termo_busca",
                ],
            )
            if mode == "w":
                writer.writeheader()
            for r in records:
                writer.writerow(asdict(r))

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Scraper de decisões do TJ‑SP")
    parser.add_argument("--output", "-o", type=Path, default=Path("decisoes_tjsp.csv"), help="CSV de saída")
    parser.add_argument("--headless", action="store_true", help="Executa Chrome em headless")
    args = parser.parse_args()

    TJSPScraper(headless=args.headless).run(output_path=args.output)
