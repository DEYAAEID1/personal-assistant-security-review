import json, sqlite3, tempfile, unittest
from pathlib import Path
from personal_assistant.memory import initialize, remember, list_memory, recall, set_status, import_seed

class MemoryTests(unittest.TestCase):
 def setUp(self):
  self.db=sqlite3.connect(":memory:"); self.db.row_factory=sqlite3.Row; initialize(self.db)
 def tearDown(self): self.db.close()
 def test_consent_and_secret_policy(self):
  with self.assertRaises(PermissionError): remember(self.db,kind="profile",key="x",value="y")
  with self.assertRaises(PermissionError): remember(self.db,kind="profile",key="x",value="y",consent=True,sensitivity="secret")
 def test_sensitive_requires_reason(self):
  with self.assertRaises(PermissionError): remember(self.db,kind="episode",key="x",value="y",consent=True,sensitivity="sensitive")
  remember(self.db,kind="episode",key="x",value="y",consent=True,sensitivity="sensitive",sensitive_consent=True,justification="explicit test")
 def test_seed_import_idempotent(self):
  seed_data={"schema_version":"1.0","profile":{"preferred_language":{"value":"ar","source":"user_context","user_confirmed":True}},
    "preferences":[{"key":"communication_style","value":"clear Arabic","user_confirmed":True}],
    "projects":[{"key":"local_personal_assistant","status":"in_design","value":"Qwen"}]}
  with tempfile.TemporaryDirectory() as folder:
   seed=Path(folder)/"seed.json"; seed.write_text(json.dumps(seed_data),encoding="utf-8")
   first=import_seed(self.db,seed); second=import_seed(self.db,seed)
  self.assertGreater(first,0); self.assertEqual(second,0)
  self.assertTrue(any(x["key"]=="preferred_language" for x in list_memory(self.db)))
 def test_recall_matches_arabic_terms_and_synonyms(self):
  remember(self.db,kind="project",key="local_assistant",value={"name":"Qwen personal assistant"},consent=True,user_confirmed=True)
  rows=recall(self.db,"شو بتعرف عن مشروع المساعد؟")
  self.assertEqual(len(rows),1)
  self.assertEqual(rows[0]["key"],"local_assistant")
 def test_recall_understands_arabic_language_synonym(self):
  remember(self.db,kind="profile",key="preferred_language",value="Arabic",consent=True,user_confirmed=True)
  self.assertEqual(len(recall(self.db,"ما هي لغتي المفضلة؟")),1)
 def test_recall_matches_multiple_terms_without_full_phrase(self):
  remember(self.db,kind="profile",key="preferred_language",value="Arabic",consent=True,user_confirmed=True)
  self.assertEqual(len(recall(self.db,"language Arabic")),1)
 def test_arabic_conversational_fillers_do_not_block_memory_search(self):
  remember(self.db,kind="profile",key="preferred_language",value="Arabic",consent=True,user_confirmed=True)
  self.assertEqual(len(recall(self.db,"احكيلي شو بتتذكر عن اللغة المفضلة")),1)
 def test_recall_and_status(self):
  item=remember(self.db,kind="preference",key="language",value="Arabic",consent=True,user_confirmed=True)
  self.assertEqual(len(recall(self.db,"Arabic")),1)
  set_status(self.db,item["id"],"superseded",consent=True)
  self.assertEqual(list_memory(self.db),[])
  self.assertEqual(list_memory(self.db,include_archived=True)[0]["status"],"superseded")
if __name__=="__main__": unittest.main()
