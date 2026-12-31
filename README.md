# Warband Decompiler 1.0.0

**[Télécharger pour Windows x64](https://github.com/Gondolin54/Warband-Decompiler/releases/download/v1.0.0/Warband-Decompiler-1.0.0-win-x64.exe)** · [Notes de version et empreinte SHA-256](https://github.com/Gondolin54/Warband-Decompiler/releases/tag/v1.0.0)

Lancez l’exécutable directement pour ouvrir l’interface, ou utilisez `python warband.py` depuis les sources avec Python 3.10 ou plus récent et Tk.

Outil autonome pour transformer les tables TXT de Warband en fichiers Python éditables, puis reconstruire les TXT dans un dossier séparé. L’interface propose le français et l’anglais. La version Windows x64 est portable et ne demande aucune installation de Python.

## Premier essai

1. Lancez **Warband Decompiler.exe**. Le programme cherche Napoleonic Wars dans les bibliothèques Steam.
2. Dans **Module ou patch**, sélectionnez le dossier contenant `scripts.txt` ou un fichier TXT isolé avec son nom Warband d’origine. Pour retrouver les noms des objets, choisissez de préférence le module complet.
3. Vérifiez le chemin proposé dans **Projet Python**. Ce dossier doit être nouveau et situé hors du module. Cliquez sur **Décompiler et vérifier**.
4. Cliquez sur **Ouvrir le résultat**. Le programme a déjà relu les fichiers Python et vérifié les SHA-256 reconstruits pour chaque table.
5. Modifiez une copie du projet. Pour la reprendre, utilisez **Existant…** puis **Vérifier**. Une différence attendue indique quelle table a changé.
6. Choisissez un dossier neuf dans **Sortie TXT** et cliquez sur **Recompiler**. Examinez les différences et testez sur une copie du module, avec ses ressources. L’outil ne déploie rien en jeu.

## Exemple d’édition

Dans `module_scripts.py`, une entrée de la liste `scripts` peut prendre cette forme.

```python
('test_compteur', [
    (assign, ':local_0', 2),
    (val_add, ':local_0', 1),
    (assign, reg1, ':local_0'),
]),
```

Ajoutez ce tuple juste avant le dernier `]` de la liste. Dans un autre bloc d’opérations, `(call_script, 'script_test_compteur'),` appelle le script ajouté. Il écrit 3 dans le registre 1. L’exemple sert à tester sur une copie. Son effet dépend du contexte d’appel.

Dans `module_strings.py`, conservez le premier élément de chaque tuple comme identifiant et modifiez le texte du second élément. Les fichiers Python sont en UTF-8. Si le TXT original utilise une autre page de codes, le texte modifié doit rester représentable dans celle-ci.

## Ce que contient le projet

- Les `module_*.py` contiennent les listes et les tuples éditables. La première ligne de commentaire décrivant les champs permet de lire chaque table. Les positions des entrées sont indiquées par des commentaires numérotés.
- `wb_symbols.py` donne les valeurs des opérations, registres et événements à l’éditeur. Le compilateur utilise son dictionnaire interne. Pour les opérations spécifiques à un mod, les codes numériques restent acceptés.
- `warband.json` conserve le profil, les nombres d’entrées, les encodages, les empreintes des fichiers, les variantes de représentation et les diagnostics d’origine. `layout/` conserve les séparateurs compressés. Gardez ces éléments ensemble.
- Le lecteur accepte une affectation de liste par fichier, les tuples, les littéraux, les noms connus et les combinaisons par `|`. Il lit un arbre syntaxique et n’exécute pas de programme Python. Les boucles Python, appels de fonctions, imports supplémentaires et générateurs ne font pas partie du format.
- Le profil **NW** indique des cibles directes de `call_script`, **Native** des cibles avec le type 13, **Mixed** les deux, **Unknown** l’absence de preuve dans les tables choisies. Ce diagnostic décrit l’encodage observé. Il ne prouve pas l’identité commerciale du module.
- Les références aux objets utilisent leur préfixe et leur nom. Les chaînes `$nom`, `:local_N` et `@texte` désignent une globale, une variable locale numérotée et un texte rapide. Les formes `raw:` et `tag:` conservent les exceptions au profil. Un indice ambigu ou inconnu peut rester numérique. Réutilisez les noms de variables et de textes déjà présents ou ajoutez les entrées correspondantes à leurs tables.
- Gardez l’ordre et les identifiants des entrées existantes. Certaines références sont des entiers impossibles à distinguer d’une constante. Ajoutez les entrées à la fin. Un renommage ou un déplacement ne recalcule pas ces indices numériques.

## Périmètre et limites

Trente tables reconnues, selon celles présentes dans le dossier.

| Famille | Noms des fichiers sans extension TXT |
|---|---|
| Scripts et événements | scripts, mission_templates, triggers, simple_triggers, presentations, menus, conversation, tableau_materials |
| Monde et objets | item_kinds1, scene_props, scenes, map_icons, parties, party_templates, factions, quests |
| Personnages | troops, skills, skins, actions |
| Ressources référencées | meshes, particle_systems, music, sounds, postfx |
| Textes et identifiants | strings, quick_strings, info_pages, variables, dialog_states |

Les noms perdus des variables locales, commentaires, macros, constantes d’auteur et expressions d’origine ne sont pas récupérables de façon certaine. Le projet se recompile avec **Warband Decompiler**. Certaines structures étendues conservent des champs compilés et diffèrent du Module System historique. Le remplacement direct d’un projet TaleWorlds complet n’est pas garanti.

Les tables intactes sont contrôlées par SHA-256. Les tables modifiées sont réécrites dans une mise en forme standard et relues. La validation structurelle ne garantit pas la logique du mod. Les fichiers de suivi du compilateur (`tag_uses.txt`, `variable_uses.txt`), la configuration, les ressources, les scènes binaires, les shaders et les extensions hors des trente tables ne sont pas exportés. Le dossier TXT reconstruit seul ne constitue donc pas une installation jouable. Aucun asset ni fichier de mod n’est fourni avec le programme.

## Ligne de commande et tests

Avec les sources et Python 3.10 ou plus récent, depuis le dossier de l’outil.

```powershell
python -B warband.py decompile "D:\Modules\Mon Mod" "D:\Essais\Projet"
python -B warband.py verify "D:\Essais\Projet"
python -B warband.py rebuild "D:\Essais\Projet" "D:\Essais\Reconstruction"
python -B -m unittest -v
```

Le binaire graphique accepte les mêmes arguments. Ajoutez `--report chemin-neuf.json` pour enregistrer son bilan et attendez la fin du processus. Le code de sortie vaut 0 pour un succès, 1 si `verify` détecte des différences, 2 en cas d’erreur de traitement. Sans argument, la fenêtre s’ouvre.

## Reproduire les contrôles

- `make_catalog.py` extrait uniquement les associations numériques, noms d’API et positions d’arguments depuis le [Module System NW 1.210 de TaleWorlds](https://download.taleworlds.com/mb_warband_napoleonic_wars_source_1210.zip). L’archive est vérifiée par SHA-256, lue en mémoire et jamais exécutée. Le dictionnaire `opcodes.json` est déjà fourni.
- `python -B check_nw.py archive.zip projet_NW` compare le projet NW 1.210 aux identifiants, opérations, arités et cibles d’appel de la source officielle.
- `python -B validate_release.py "Warband Decompiler.exe" dossier_neuf archive.zip "NW=chemin_NW" "NWE=chemin_Extended" "Native=chemin_Native" "Patch=chemin_du_scripts.txt"` exécute les tests sur copies. Le premier paramètre doit désigner un binaire de confiance. Les fichiers de test demeurent privés.
- Construction Windows testée avec Python 3.12.10 et PyInstaller 6.22.2 depuis le dossier des sources, avec un dossier temporaire neuf.

```powershell
$tempBuild = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
python -B -m PyInstaller --name "Warband Decompiler" --onefile --windowed --noupx --clean --add-data "$PWD\opcodes.json:." --distpath "$tempBuild\dist" --workpath "$tempBuild\temp" --specpath "$tempBuild" --exclude-module numpy --exclude-module PIL "$PWD\warband.py"
```

Aucune dépendance à cuellius/decomp. Les essais de comparaison ont été conduits séparément. N’utilisez et ne partagez des fichiers de module qu’avec les autorisations appropriées.
