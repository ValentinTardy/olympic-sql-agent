"""Notes métier données au LLM avec le schéma, pour éviter les pièges connus."""

TABLE_NOTES = {
    "FactParticipation": (
        "Table de faits : une ligne par athlète et par épreuve à des JO. "
        "Colonnes UNIQUEMENT : athlete_id, Sport, NOC, Games, Medal. Elle n'a PAS Season, Year, "
        "City, Event ni Team : filtrer la saison avec Games LIKE '%Winter', ou passer par athletes. "
        "Medal vaut 'Gold', 'Silver', 'Bronze' ou NULL (pas de médaille). "
        "Pas de colonne Event : une médaille par équipe compte une fois par athlète. "
        "Pour compter les médailles « officielles », utiliser la table athletes "
        "avec COUNT(DISTINCT (Games, Event, Medal, NOC))."
    ),
    "DimAthlete": (
        "ATTENTION : athlete_id n'est PAS unique (une ligne par âge/taille/poids différent). "
        "Compter les athlètes avec COUNT(DISTINCT athlete_id). "
        "Avant une jointure, dédoublonner : SELECT DISTINCT athlete_id, Name, Sex FROM DimAthlete."
    ),
    "DimCountry": (
        "ATTENTION : NOC n'est PAS unique (plusieurs noms d'équipe ou de club par NOC). "
        "NOC est le code pays à 3 lettres (FRA, USA...). Joindre sur NOC fait des doublons : "
        "préférer filtrer directement FactParticipation.NOC."
    ),
    "DimOlympics": (
        "Games = '2016 Summer', Season = 'Summer' ou 'Winter'. ATTENTION : '1956 Summer' a 2 lignes "
        "(Melbourne et Stockholm). Compter les éditions avec COUNT(DISTINCT Games). Pour joindre, "
        "utiliser (SELECT DISTINCT Games, Year, Season FROM DimOlympics)."
    ),
    "DimSport": "Liste des sports (66).",
    "athletes": (
        "Table plate (couche Silver) avec toutes les colonnes, dont Event, Year, Season, City, Team. "
        "L'identifiant athlète s'y appelle ID (PAS athlete_id). Medal NULL = pas de médaille. "
        "Utile quand on a besoin de l'épreuve (Event)."
    ),
}
