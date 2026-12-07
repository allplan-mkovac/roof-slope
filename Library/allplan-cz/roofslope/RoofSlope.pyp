<?xml version="1.0" encoding="utf-8"?>
<Element xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:noNamespaceSchemaLocation="https://pythonparts.allplan.com/2027/schemas/PythonPart.xsd">
  <Script>
    <Name>allplan-cz\roofslope\RoofSlope.py</Name>
    <Title>Spádování střechy – test</Title>
    <Version>1.0</Version>
  </Script>
  <Constants>
    <Constant>
      <Name>EVENT_ADD_DRAIN</Name>
      <Value>1001</Value>
      <ValueType>Integer</ValueType>
    </Constant>
    <Constant>
      <Name>EVENT_ADD_OBSTACLE</Name>
      <Value>1002</Value>
      <ValueType>Integer</ValueType>
    </Constant>
    <Constant>
      <Name>EVENT_DEL_OBSTACLE</Name>
      <Value>1003</Value>
      <ValueType>Integer</ValueType>
    </Constant>
    <Constant>
      <Name>EVENT_NEW_OUTLINE</Name>
      <Value>1004</Value>
      <ValueType>Integer</ValueType>
    </Constant>
    <Constant>
      <Name>EVENT_PUBLISH_PLANE</Name>
      <Value>1005</Value>
      <ValueType>Integer</ValueType>
    </Constant>
    <Constant>
      <Name>EVENT_CALCULATE</Name>
      <Value>1006</Value>
      <ValueType>Integer</ValueType>
    </Constant>
    <Constant>
      <Name>EVENT_IMPORT_SLAB</Name>
      <Value>1007</Value>
      <ValueType>Integer</ValueType>
    </Constant>
    <Constant>
      <Name>EVENT_UNLINK_SLAB</Name>
      <Value>1008</Value>
      <ValueType>Integer</ValueType>
    </Constant>
  </Constants>
  <Page>
    <Name>Page1</Name>
    <Text>Spádování</Text>
    <Parameters>
      <Parameter>
        <Name>AutoCalculate</Name>
        <Text>Automaticky počítat spády</Text>
        <Value>True</Value>
        <ValueType>CheckBox</ValueType>
      </Parameter>
      <Parameter>
        <Name>CalculateRow</Name>
        <Text/>
        <Value>OVERALL</Value>
        <ValueType>Row</ValueType>
        <Parameters>
          <Parameter>
            <Name>Calculate</Name>
            <Text>Vypočítat spády</Text>
            <EventId>EVENT_CALCULATE</EventId>
            <ValueType>Button</ValueType>
          </Parameter>
        </Parameters>
      </Parameter>
      <Parameter>
        <Name>Slope</Name>
        <Text>Spád [%]</Text>
        <Value>2</Value>
        <ValueType>Double</ValueType>
      </Parameter>
      <Parameter>
        <Name>DrainWidth</Name>
        <Text>Vpust šířka</Text>
        <Value>100</Value>
        <ValueType>Length</ValueType>
      </Parameter>
      <Parameter>
        <Name>DrainHeight</Name>
        <Text>Vpust délka</Text>
        <Value>100</Value>
        <ValueType>Length</ValueType>
      </Parameter>
      <Parameter>
        <Name>DrainAngle</Name>
        <Text>Natočení vpustí</Text>
        <Value>0</Value>
        <ValueType>Angle</ValueType>
      </Parameter>
      <Parameter>
        <Name>DrainZ</Name>
        <Text>Výška vpusti Z</Text>
        <Value>0</Value>
        <ValueType>Length</ValueType>
      </Parameter>
      <Parameter>
        <Name>MinThickness</Name>
        <Text>Min. tloušťka u vpusti</Text>
        <Value>20</Value>
        <ValueType>Length</ValueType>
      </Parameter>
      <Parameter>
        <Name>PlaneName</Name>
        <Text>Název vztažné roviny</Text>
        <Value>Spádování střechy</Value>
        <ValueType>String</ValueType>
      </Parameter>
      <Parameter>
        <Name>PublishPlaneRow</Name>
        <Text/>
        <Value>OVERALL</Value>
        <ValueType>Row</ValueType>
        <Parameters>
          <Parameter>
            <Name>PublishPlane</Name>
            <Text>Vytvořit podklad pro model rovin</Text>
            <EventId>EVENT_PUBLISH_PLANE</EventId>
            <ValueType>Button</ValueType>
          </Parameter>
        </Parameters>
      </Parameter>
      <Parameter>
        <Name>ActiveObstacle</Name>
        <Text>Aktivní prvek</Text>
        <Value>-</Value>
        <ValueType>StringComboBox</ValueType>
        <ValueList>-|Obrys</ValueList>
      </Parameter>
      <Parameter>
        <Name>SelDrainWidth</Name>
        <Text>Vybraná vpust – šířka</Text>
        <Value>300</Value>
        <ValueType>Length</ValueType>
      </Parameter>
      <Parameter>
        <Name>SelDrainHeight</Name>
        <Text>Vybraná vpust – výška</Text>
        <Value>300</Value>
        <ValueType>Length</ValueType>
      </Parameter>
      <Parameter>
        <Name>SelDrainZ</Name>
        <Text>Vybraná vpust – Z</Text>
        <Value>0</Value>
        <ValueType>Length</ValueType>
      </Parameter>
      <Parameter>
        <Name>Row1</Name>
        <Text/>
        <ValueType>Row</ValueType>
        <Parameters>
          <Parameter>
            <Name>ImportSlab</Name>
            <Text>Převzít desku</Text>
            <EventId>EVENT_IMPORT_SLAB</EventId>
            <ValueType>Button</ValueType>
          </Parameter>
          <Parameter>
            <Name>UnlinkSlab</Name>
            <Text>Zrušit vazbu na desku</Text>
            <EventId>EVENT_UNLINK_SLAB</EventId>
            <ValueType>Button</ValueType>
          </Parameter>
          <Parameter>
            <Name>AddDrain</Name>
            <Text>Vložit vpust</Text>
            <EventId>EVENT_ADD_DRAIN</EventId>
            <ValueType>Button</ValueType>
          </Parameter>
          <Parameter>
            <Name>NewOutline</Name>
            <Text>Nový obrys</Text>
            <EventId>EVENT_NEW_OUTLINE</EventId>
            <Enable>not SlabLinked</Enable>
            <ValueType>Button</ValueType>
          </Parameter>
        </Parameters>
      </Parameter>
      <Parameter>
        <Name>Row2</Name>
        <Text/>
        <ValueType>Row</ValueType>
        <Parameters>
          <Parameter>
            <Name>AddObstacle</Name>
            <Text>Přidat překážku</Text>
            <EventId>EVENT_ADD_OBSTACLE</EventId>
            <Enable>not SlabLinked</Enable>
            <ValueType>Button</ValueType>
          </Parameter>
          <Parameter>
            <Name>DelObstacle</Name>
            <Text>Smazat překážku</Text>
            <EventId>EVENT_DEL_OBSTACLE</EventId>
            <Enable>not SlabLinked</Enable>
            <ValueType>Button</ValueType>
          </Parameter>
        </Parameters>
      </Parameter>
    </Parameters>
  </Page>
  <Page>
    <Name>Page2</Name>
    <Text>Vzhled náhledu</Text>
    <Parameters>
      <Parameter><Name>OutlinePen</Name><Text>Obrys – tloušťka</Text><Value>1</Value><ValueType>Pen</ValueType></Parameter>
      <Parameter><Name>OutlineStroke</Name><Text>Obrys – typ čáry</Text><Value>1</Value><ValueType>Stroke</ValueType></Parameter>
      <Parameter><Name>OutlineColor</Name><Text>Obrys – barva</Text><Value>1</Value><ValueType>Color</ValueType></Parameter>
      <Parameter><Name>ObstaclePen</Name><Text>Překážky – tloušťka</Text><Value>1</Value><ValueType>Pen</ValueType></Parameter>
      <Parameter><Name>ObstacleStroke</Name><Text>Překážky – typ čáry</Text><Value>1</Value><ValueType>Stroke</ValueType></Parameter>
      <Parameter><Name>ObstacleColor</Name><Text>Překážky – barva</Text><Value>1</Value><ValueType>Color</ValueType></Parameter>
      <Parameter><Name>SelectedPen</Name><Text>Aktivní prvek – tloušťka</Text><Value>1</Value><ValueType>Pen</ValueType></Parameter>
      <Parameter><Name>SelectedStroke</Name><Text>Aktivní prvek – typ čáry</Text><Value>1</Value><ValueType>Stroke</ValueType></Parameter>
      <Parameter><Name>SelectedColor</Name><Text>Aktivní prvek – barva</Text><Value>3</Value><ValueType>Color</ValueType></Parameter>
      <Parameter><Name>DrainPen</Name><Text>Vpusti – tloušťka</Text><Value>1</Value><ValueType>Pen</ValueType></Parameter>
      <Parameter><Name>DrainStroke</Name><Text>Vpusti – typ čáry</Text><Value>1</Value><ValueType>Stroke</ValueType></Parameter>
      <Parameter><Name>DrainColor</Name><Text>Vpusti – barva</Text><Value>2</Value><ValueType>Color</ValueType></Parameter>
      <Parameter>
        <Name>MarkArrowExp</Name>
        <Text>Šipka značky sklonu</Text>
        <ValueType>Expander</ValueType>
        <Parameters>
          <Parameter>
            <Name>MarkArrowLength</Name>
            <Text>Délka šipky</Text>
            <Value>1000</Value>
            <ValueType>Length</ValueType>
            <MinValue>1</MinValue>
          </Parameter>
          <Parameter>
            <Name>MarkArrowHeadLength</Name>
            <Text>Délka hrotu</Text>
            <Value>125</Value>
            <ValueType>Length</ValueType>
            <MinValue>1</MinValue>
          </Parameter>
          <Parameter>
            <Name>MarkArrowHeadWidth</Name>
            <Text>Šířka hrotu</Text>
            <Value>125</Value>
            <ValueType>Length</ValueType>
            <MinValue>1</MinValue>
          </Parameter>
        </Parameters>
      </Parameter>
      <Parameter>
        <Name>TextExp</Name>
        <Text>Text značky sklonu</Text>
        <ValueType>Expander</ValueType>
        <Parameters>
          <Parameter>
            <Name/>
            <Text/>
            <Value>etc\PythonPartsFramework\ParameterIncludes\TextProperties.incl</Value>
            <ValueType>Include</ValueType>
          </Parameter>
        </Parameters>
      </Parameter>
    </Parameters>
  </Page>
  <Page>
    <Name>__HiddenPage__</Name>
    <Text/>
    <Parameters>
      <Parameter>
        <Name>DataJson</Name>
        <Value></Value>
        <ValueType>String</ValueType>
      </Parameter>
      <Parameter>
        <Name>PlaneUuid</Name>
        <Value></Value>
        <ValueType>String</ValueType>
      </Parameter>
      <Parameter>
        <Name>PlaneOwnerUuid</Name>
        <Value></Value>
        <ValueType>String</ValueType>
      </Parameter>
      <Parameter>
        <Name>SlabLinked</Name>
        <Value>False</Value>
        <ValueType>CheckBox</ValueType>
      </Parameter>
      <Parameter>
        <Name>HandleDummy</Name>
        <Value></Value>
        <ValueType>String</ValueType>
        <Persistent>NO</Persistent>
      </Parameter>
    </Parameters>
  </Page>
</Element>
