from ai.csv_data import read_log
from cesium_entity import CesiumEntity
from .parser import Parser

class CSVParser(Parser):
    def __init__(self):
        super().__init__()
        self.name = "csv_parser"
        self.initDefaultEntitiy()
        self.initEntities()

    def parse(self, filename, cfg=None):
        csv, self.analysis = read_log(filename, cfg or {})
        self.datadict = {"data": csv}
        return self.datadict, self.entities

    def initDefaultEntitiy(self):
        self.default_entity = CesiumEntity(
            color="#ffffff",
            pathColor="#0000ff",
            name='csv default entity',
            alpha=1,
            useRPY=True,
            useXYZ=False,
            position={
                'table':'data',
                'longitude':'lon',
                'lattitude':'lat',
                'altitude':'altitude',
            },
            attitude={
                'table':'data',
                'roll':'roll',
                'pitch':'pitch',
                'yaw':'yaw',
            })


    def setDefaultEntities(self):
        self.addEntity(self.default_entity)
