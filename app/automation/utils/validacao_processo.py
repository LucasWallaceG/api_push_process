"""
Validacao do numero CNJ antes de abrir o navegador.

O robo so atua no PJe da Justica do Trabalho (pje.trtNN.jus.br). O campo
"tribunal" da mensagem e montado por quem publica a partir dos digitos TR do
numero, sem olhar o ramo da Justica (J). Assim, um processo da Justica Estadual
como 0027185-40.2015.8.17.0001 (TJPE) chegava como "tribunal 17" e o robo abria
o TRT 17 (Espirito Santo), gastando o navegador para responder "Processo nao
localizado", uma informacao enganosa para quem le o retorno.

validar_processo() decide, sem abrir o navegador, se a mensagem pode seguir.
Ela nunca levanta excecao: qualquer resultado inesperado vira um retorno claro.

Formato CNJ (Resolucao CNJ 65/2008): NNNNNNN-DD.AAAA.J.TR.OOOO
  NNNNNNN sequencial | DD digito verificador | AAAA ano | J ramo da Justica
  TR tribunal | OOOO origem (vara)
"""

import re

_PADRAO_CNJ = re.compile(r"^(\d{7})-(\d{2})\.(\d{4})\.(\d)\.(\d{2})\.(\d{4})$")

RAMO_TRABALHO = "5"

_RAMOS = {
    "1": "Supremo Tribunal Federal",
    "2": "Conselho Nacional de Justiça",
    "3": "Superior Tribunal de Justiça",
    "4": "Justiça Federal",
    "5": "Justiça do Trabalho",
    "6": "Justiça Eleitoral",
    "7": "Justiça Militar da União",
    "8": "Justiça Estadual",
    "9": "Justiça Militar Estadual",
}

# Codigo TR dos tribunais estaduais (J=8) e eleitorais (J=6): ordem alfabetica
# do nome do estado, conforme a Resolucao CNJ 65/2008.
_UF_POR_TR = {
    "01": "AC", "02": "AL", "03": "AP", "04": "AM", "05": "BA", "06": "CE",
    "07": "DF", "08": "ES", "09": "GO", "10": "MA", "11": "MT", "12": "MS",
    "13": "MG", "14": "PA", "15": "PB", "16": "PR", "17": "PE", "18": "PI",
    "19": "RJ", "20": "RN", "21": "RS", "22": "RO", "23": "RR", "24": "SC",
    "25": "SE", "26": "SP", "27": "TO",
}


def _nome_tribunal(ramo, tr):
    """Sigla legivel do tribunal de origem, para a mensagem ao usuario."""
    uf = _UF_POR_TR.get(tr)
    if ramo == "8" and uf:
        return f"TJ{uf}"
    if ramo == "6" and uf:
        return f"TRE-{uf}"
    if ramo == "4" and tr != "90":
        return f"TRF{int(tr)}"
    if ramo == "9" and uf:
        return f"TJM-{uf}"
    return None


def _digito_verificador_ok(n, dd, aaaa, j, tr, oooo):
    """Confere o DV pelo modulo 97 (ISO 7064), como define a Resolucao CNJ 65."""
    return int(f"{n}{aaaa}{j}{tr}{oooo}{dd}") % 97 == 1


def _resultado(ok, status=None, mensagem=None, trt=None):
    return {"ok": ok, "status": status, "mensagem": mensagem, "trt": trt}


def validar_processo(numero_processo, tribunal):
    """
    Retorna dict {ok, status, mensagem, trt}.

    Aceita o numero formatado ou com 20 digitos crus. O "tribunal" e comparado
    numericamente ("5" == "05").

    - ok=True: pode seguir; trt e o numero do TRT (int) confirmado pelo processo.
    - ok=False: nao abrir o navegador; responder com status e mensagem.
        status "AVISO": processo de outro ramo da Justica. Nada a fazer, nao e erro do robo.
        status "ERRO" : dado de cadastro inconsistente (numero invalido ou
                        tribunal que nao bate com o numero). Precisa de correcao.
    """
    numero = (numero_processo or "").strip()

    if not numero:
        return _resultado(
            False, "ERRO",
            "Número do processo não informado na solicitação. Nenhuma ação foi feita no PJe.",
        )

    # Numero sem pontuacao (20 digitos crus): formata para o padrao CNJ.
    if re.fullmatch(r"\d{20}", numero):
        numero = (f"{numero[:7]}-{numero[7:9]}.{numero[9:13]}."
                  f"{numero[13]}.{numero[14:16]}.{numero[16:]}")

    m = _PADRAO_CNJ.match(numero)
    if not m:
        return _resultado(
            False, "ERRO",
            f"Número do processo '{numero}' fora do padrão CNJ "
            "(NNNNNNN-DD.AAAA.J.TR.OOOO). Corrija o cadastro. "
            "Nenhuma ação foi feita no PJe.",
        )

    n, dd, aaaa, j, tr, oooo = m.groups()

    if not _digito_verificador_ok(n, dd, aaaa, j, tr, oooo):
        return _resultado(
            False, "ERRO",
            f"Número do processo '{numero}' com dígito verificador inválido "
            "(provável erro de digitação). Corrija o cadastro. "
            "Nenhuma ação foi feita no PJe.",
        )

    if j != RAMO_TRABALHO:
        ramo = _RAMOS.get(j, f"ramo {j}")
        sigla = _nome_tribunal(j, tr)
        origem = f"{sigla}, código {j}.{tr}" if sigla else f"código {j}.{tr}"
        return _resultado(
            False, "AVISO",
            f"Processo da {ramo} ({origem}), fora da Justiça do Trabalho. "
            "O push do PJe da Justiça do Trabalho não se aplica a este processo; "
            "nenhuma ação foi feita no PJe.",
        )

    trt_numero = int(tr)

    if trt_numero == 0:
        # ERRO (e nao AVISO), combinado com o tarefas-jrs: com TR=00 o campo
        # "tribunal" vem do cadastro e nao do numero, entao o dado e inconsistente.
        return _resultado(
            False, "ERRO",
            "Processo do Tribunal Superior do Trabalho (TST, código 5.00). "
            "A automação atua apenas nos TRTs; confira o cadastro. "
            "Nenhuma ação foi feita no PJe.",
        )

    try:
        tribunal_informado = int(str(tribunal).strip())
    except (TypeError, ValueError):
        tribunal_informado = None

    if tribunal_informado != trt_numero:
        return _resultado(
            False, "ERRO",
            f"Tribunal informado ({tribunal if tribunal not in (None, '') else 'vazio'}) "
            f"não corresponde ao número do processo, que é do TRT {trt_numero}. "
            "Corrija o cadastro. Nenhuma ação foi feita no PJe.",
        )

    return _resultado(True, trt=trt_numero)
