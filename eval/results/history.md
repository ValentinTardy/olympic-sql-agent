# Historique des scores (qwen2.5:7b, local)

| Version | Changement | Score |
|---|---|---|
| v1 | Première version (barème initial) | 14/20 (70 %) |
| v2 | Barème corrigé (« quel X » ne note que X), vocabulaire défini dans le prompt, colonnes absentes signalées par table, relance après erreur SQL, refus de répondre sans résultat fiable | 16/20 (80 %) |
| v3 | Exemples SQL dans le prompt (few-shot, questions différentes de l'éval), règle âge/taille via athletes, nouvel essai si erreur d'infra | 18/20 (90 %) |

## Après la v3

- **Q17 reformulée.** L'ancienne formulation (« en comptant une seule médaille par épreuve pour
  les sports d'équipe ») a été comprise comme « seulement les sports d'équipe » : la question était
  ambiguë. Nouvelle formulation : « toutes épreuves confondues, une médaille gagnée en équipe comptant
  pour une seule ». Le 18/20 de la v3 a été mesuré avec l'ancienne formulation.
- **Nouveau contrôle : chiffres non fondés.** En v3, 2 réponses sur 20 contenaient un chiffre absent du
  résultat SQL (Q10 « plus de 10 000 participations », Q11 « 9397 athlètes ») alors que le résultat SQL
  était juste. Ce contrôle est désormais calculé à chaque run (`eval/grounding.py`), sans second LLM.
