# Roof slope

Experimentální PythonPart pro ALLPLAN 2027 navrhuje rovinné spádování ploché střechy ke čtvercovým vpustím. Obrys a překážky lze zadat ručně nebo převzít z desky; vazba na desku se aktualizuje při otevření PythonPartu.

## Instalace

Stáhněte soubor `RoofSlope.allep` z vydání a přetáhněte jej do ALLPLANu. Balíček se instaluje do kancelářských dat **STD** a vyžaduje balíčky NumPy a Shapely; instalátor je nainstaluje podle `requirements.in`. PythonPart najdete v knihovně `allplan-cz-roofslope`.

## Vydání

Nastavte `plugin.version` v `install-config.yml` a vytvořte tag se stejnou verzí, například `0.1.0`. GitHub Actions sestaví ALLEP a vytvoří koncept vydání. Vydání je nutné zkontrolovat a ručně publikovat.

## Omezení

Geometrie navázané desky se nenačítá průběžně, ale při opětovném otevření PythonPartu. Vytvoření nové vztažné plochy nahrazuje předchozí plochu novým prvkem s novým UUID; přímé vazby na předchozí plochu se nepřenášejí. Funkčnost balíčku na jiné instalaci ALLPLANu je nutné ověřit.
