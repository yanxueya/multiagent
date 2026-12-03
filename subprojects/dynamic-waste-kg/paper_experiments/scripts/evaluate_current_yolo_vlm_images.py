"""Validate the referenced historical subset without copying images."""
from run_current_yolo_on_vlm_images import KG,YOLO,KNOWN_VISUAL_CLASSES,sha
from wastekg.yolo.evaluation import build_segmentation_evaluation_summary,write_evaluation_artifacts
import json,argparse

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--model',choices=['A','B'],default='B')
    args=parser.parse_args()
    root=KG/'artifacts/current_yolo_vlm_images_20260904'
    weights=KG/('artifacts/training_records/completed_baseline_20260904/weights/best.pt' if args.model=='A' else 'artifacts/lab_model_b_test_20260904/frozen_model_b/weights/best.pt')
    output=root/('evaluation_model_a' if args.model=='A' else 'evaluation')
    metrics=YOLO(str(weights)).val(data=str(root/'data.yaml'),split='test',imgsz=640,batch=4,
                                  device=0,workers=2,plots=True,project=str(output),name='ultralytics',exist_ok=True)
    summary=build_segmentation_evaluation_summary(class_names=KNOWN_VISUAL_CLASSES,box_metric=metrics.box,
        mask_metric=metrics.seg,class_instance_counts=metrics.nt_per_class,speed_ms=metrics.speed,split='test',image_count=18)
    write_evaluation_artifacts(summary,output,metadata={'model':args.model,'weights_sha256':sha(weights),
        'data_yaml':str(root/'data.yaml'),'image_list_sha256':sha(root/'images.txt'),'imgsz':640,'batch':4,
        'scope':'Current canonical 11-class labels, 18 images/567 instances. Prediction previews and latency use conf .10; mAP uses standard validation threshold sweep.'})
    print(json.dumps(summary['overall'],indent=2))

if __name__=='__main__':main()
