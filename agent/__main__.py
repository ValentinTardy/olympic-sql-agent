"""Usage : python -m agent "Combien de médailles d'or la France a-t-elle gagnées ?" [-v]"""

import argparse

import anyio

from .loop import ask


def main():
    parser = argparse.ArgumentParser(description="Pose une question au lakehouse olympique.")
    parser.add_argument("question")
    parser.add_argument("-v", "--verbose", action="store_true", help="affiche les requêtes SQL")
    args = parser.parse_args()

    result = anyio.run(ask, args.question)

    if args.verbose:
        for i, sql in enumerate(result.sql, 1):
            print(f"[SQL {i}] {sql}")
        print(f"[{result.steps} étape(s)]")
    print(result.answer)


if __name__ == "__main__":
    main()
