import tempfile
import unittest
from pathlib import Path

from PIL import Image

from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
from wastekg.data.grouping import _write_data_yaml
from wastekg.data.release import inspect_dataset, materialize_public_release, original_group, select_public_records


class DatasetReleaseTests(unittest.TestCase):
    def test_original_roboflow_group(self):
        self.assertEqual(original_group('D0001_jpg.rf.somehash.jpg'),'d0001')

    def test_exact_duplicate_keeps_test_and_quarantines_conflicting_truth(self):
        records=[{'image':str(i),'label':str(i),'split':s,'issues':{},'annotation_signature':'same'}
                 for i,s in enumerate(('train','val','test'))]
        audit={'records':records,'exact_duplicate_groups':[[0,1,2]],
               'filename_group_cross_split':[],'near_cross_split_candidates':[]}
        kept,excluded=select_public_records(audit)
        self.assertEqual([r['split'] for r in kept],['test'])
        self.assertEqual(len(excluded),2)
        records[0]['annotation_signature']='different'
        self.assertEqual(select_public_records(audit)[0],[])

    def test_release_is_independent_and_filters_bad_labels(self):
        with tempfile.TemporaryDirectory() as temp:
            source=Path(temp)/'source'; source.mkdir()
            _write_data_yaml(source,KNOWN_VISUAL_CLASSES)
            for i,split in enumerate(('train','val','test')):
                (source/'images'/split).mkdir(parents=True)
                (source/'labels'/split).mkdir(parents=True)
                Image.new('RGB',(20,20),(i*70,30,60)).save(source/'images'/split/f'codd_{split}.png')
                (source/'labels'/split/f'codd_{split}.txt').write_text('0 .1 .1 .8 .1 .8 .8\n')
            for name,label in [('cdw_bad','0 .1 .1 .8 .1 .8 .8'),('codd_invalid','10 nan .1 .8 .1 .8 .8')]:
                Image.new('RGB',(20,20),(255,255,255)).save(source/'images/train'/f'{name}.png')
                (source/'labels/train'/f'{name}.txt').write_text(label)
            audit=inspect_dataset(source,exclude_prefix='cdw')
            self.assertEqual(len(audit['excluded']),1)
            output=Path(temp)/'release'
            result=materialize_public_release(audit,output)
            self.assertEqual(sum(s['images'] for s in result['stats'].values()),3)
            self.assertFalse((output/'images/train/codd_invalid.png').exists())
            original=source/'labels/train/codd_train.txt'
            original.write_text('changed')
            self.assertNotEqual(original.read_text(),(output/'labels/train/codd_train.txt').read_text())
            with self.assertRaises(ValueError):
                materialize_public_release(audit,output)


if __name__=='__main__':
    unittest.main()
