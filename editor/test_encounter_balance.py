import unittest
from encounter_balance import adjust,rewards

class Balance(unittest.TestCase):
    def setUp(self):
        self.enemy=dict(level=1,stats=dict(hp=288,str=20,vit=8,int=17,men=8,spd=90))
        self.rule=dict(level=6,hp=150,attack=125,defense=75,perLevel=4)
    def test_stats(self):
        a=adjust(self.enemy,self.rule)
        self.assertEqual(a["stats"],dict(hp=518,str=30,vit=7,int=26,men=7,spd=90))
        self.assertEqual(a["level"],6)
        self.assertEqual(self.enemy["stats"]["hp"],288)
        self.assertEqual(a,adjust(self.enemy,self.rule))
    def test_optional(self):
        self.assertIs(adjust(self.enemy,None),self.enemy)
        self.assertEqual(adjust(self.enemy,dict(self.rule,level=0))["stats"]["hp"],432)
    def test_limits(self):
        for k,v in (("hp",0),("attack",501),("defense",True),("level",100),("perLevel",26)):
            with self.assertRaises(ValueError):adjust(self.enemy,dict(self.rule,**{k:v}))
        self.enemy["stats"]["hp"]=2147483647
        with self.assertRaises(ValueError):adjust(self.enemy,self.rule)
    def test_payout(self):
        e=dict(reward=dict(exp=30,money=30,discCoins=50,item=100001))
        r=dict(exp=125,money=150,discCoins=0)
        self.assertEqual(rewards([e,e],r),[dict(reward=dict(exp=38,money=45,discCoins=0,item=100001))]*2)
        self.assertEqual(e["reward"]["money"],30)
        for k in (-1,True,1001,"1",None):
            with self.assertRaises(ValueError):rewards([e],dict(r,exp=k))
        e["reward"]["money"]=800000000
        with self.assertRaises(ValueError):rewards([e,e],r)
