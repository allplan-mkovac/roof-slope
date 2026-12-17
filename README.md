# Roof slope / Spádování střechy

## English

**Roof slope** is an ALLPLAN 2027 PythonPart for creating a flat-roof drainage surface toward square roof drains.

### Features

- Creates a planar drainage surface with straight valleys, hips and ridges.
- Supports multiple drains, individual drain sizes and heights, and drain rotation.
- Avoids unsupported water-retaining regions and lets the roof outline and obstacles be adjusted with handles.
- Can take over a slab outline and openings and keep the association with the slab.
- Exposes a reference-plane mode for generating the 3D model surface.
- Includes English and Czech text for the palette, controls, prompts and custom error messages.

### Installation

1. Download `RoofSlope.allep` from the GitHub release.
2. Drag and drop the ALLEP file into ALLPLAN.
3. The package is installed in the ALLPLAN **STD** resources.
4. NumPy and Shapely are declared in `requirements.in` and are installed by the ALLEP installer.

The PythonPart appears under `allplan-cz\roofslope`.

### Basic usage

1. Start **Roof slope** from the Allplan Library or Actionbar.
2. Define the roof outline and add drains.
3. Optionally add obstacles or take over a slab. When a slab association is active, linked outline and opening handles are disabled.
4. Set slope, drain dimensions, height and minimum thickness.
5. Use **Calculate slopes** for an on-demand calculation or enable automatic calculation.
6. Use **Create reference plane model** to create the plane surface for the model.

Linked slab geometry is synchronized when the PythonPart is opened, not continuously while the slab is being edited.

### Limitations

- Replacing a reference plane creates a new ALLPLAN element with a new UUID; previous direct links are not transferred.
- Slab geometry must provide a usable linear 3D solid with one horizontal bottom face and closed outline/opening polygons.
- Certain internal ALLPLAN/Python exceptions may remain language-independent.

---

## Čeština

**Spádování střechy** je PythonPart pro ALLPLAN 2027, který vytváří plochu odvodnění ploché střechy ke čtvercovým vpustím.

### Funkce

- Vytváří rovinný spádový povrch s přímými úžlabími, nárožími a hřebeny.
- Podporuje více vpustí, jejich rozměry, výšky a natočení.
- Vylučuje nepodložená místa, kde by voda mohla zůstat stát, a umožňuje upravovat obrys i překážky pomocí úchytů.
- Umí převzít obrys desky a otvory a zachovat vazbu na desku.
- Nabízí vytvoření vztažné plochy pro model.
- Obsahuje české i anglické texty palety, ovládacích prvků, výzev a vlastních chybových hlášení.

### Instalace

1. Stáhněte `RoofSlope.allep` z vydání na GitHubu.
2. Přetáhněte soubor ALLEP do ALLPLANu.
3. Balíček se nainstaluje do zdrojů ALLPLANu **STD**.
4. NumPy a Shapely jsou uvedené v `requirements.in` a nainstalují se automaticky instalátorem ALLEP.

PythonPart najdete pod `allplan-cz\roofslope`.

### Základní použití

1. Spusťte **Spádování střechy** z knihovny Allplan nebo Actionbaru.
2. Zadejte obrys střechy a vložte vpusti.
3. Volitelně přidejte překážky nebo převezměte desku. Při aktivní vazbě na desku jsou úchyty obrysu a otvorů vypnuté.
4. Nastavte spád, rozměry vpustí, výšku a minimální tloušťku.
5. Pro jednorázový výpočet použijte **Vypočítat spády** nebo zapněte automatický výpočet.
6. Pomocí **Vytvořit podklad pro model rovin** vytvořte 3D vztažnou plochu.

Geometrie navázané desky se synchronizuje při otevření PythonPartu, nikoli průběžně při každé úpravě desky.

### Omezení

- Nahrazení vztažné plochy vytvoří nový prvek ALLPLANu s novým UUID; předchozí přímé vazby se nepřenášejí.
- Geometrie desky musí být platné lineární 3D těleso s jednou vodorovnou spodní plochou a uzavřeným obrysem a otvory.
- Některé interní výjimky ALLPLANu nebo Pythonu mohou zůstat jazykově neutrální.
