"""Exemplo opcional: não executado contra a API real durante a edição.
Requer SDK openai, MUSE_MODEL e MODEL_API_KEY autorizados.
Pode gerar custos; use apenas dados fictícios. Consulte a documentação Meta.
"""
import os


def main():
    from openai import OpenAI
    client = OpenAI(base_url="https://api.meta.ai/v1",
                    api_key=os.environ["MODEL_API_KEY"],
                    timeout=30.0, max_retries=0)
    response = client.responses.create(
        model=os.environ["MUSE_MODEL"],
        input="Resuma: reunião de teste às 10 h.",
    )
    print(response.output_text)


if __name__ == "__main__":
    main()
