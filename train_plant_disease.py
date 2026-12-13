"""Fine-tune MobileNetV2 on a labelled PlantVillage folder.
Expected input: data/plantvillage/<class-name>/*.(jpg|jpeg|png)
Run with Python 3.11/3.12 and TensorFlow 2.16+: python train_plant_disease.py
"""
import json
from pathlib import Path
import tensorflow as tf
ROOT=Path(__file__).resolve().parent
DATA=ROOT/'data'/'plantvillage'
OUT=ROOT/'models'; OUT.mkdir(exist_ok=True)
if not DATA.exists(): raise SystemExit('Place labelled PlantVillage image folders under data/plantvillage/<class-name>/ first.')
train=tf.keras.utils.image_dataset_from_directory(DATA,validation_split=.2,subset='training',seed=42,image_size=(224,224),batch_size=32)
valid=tf.keras.utils.image_dataset_from_directory(DATA,validation_split=.2,subset='validation',seed=42,image_size=(224,224),batch_size=32)
labels=train.class_names
preprocess=tf.keras.applications.mobilenet_v2.preprocess_input
train=train.map(lambda x,y:(preprocess(x),y),num_parallel_calls=tf.data.AUTOTUNE).prefetch(tf.data.AUTOTUNE)
valid=valid.map(lambda x,y:(preprocess(x),y),num_parallel_calls=tf.data.AUTOTUNE).prefetch(tf.data.AUTOTUNE)
base=tf.keras.applications.MobileNetV2(input_shape=(224,224,3),include_top=False,weights='imagenet')
base.trainable=False
inputs=tf.keras.Input((224,224,3)); x=base(inputs,training=False); x=tf.keras.layers.GlobalAveragePooling2D()(x); x=tf.keras.layers.Dropout(.2)(x); outputs=tf.keras.layers.Dense(len(labels),activation='softmax')(x)
model=tf.keras.Model(inputs,outputs); model.compile(optimizer='adam',loss='sparse_categorical_crossentropy',metrics=['accuracy'])
model.fit(train,validation_data=valid,epochs=8,callbacks=[tf.keras.callbacks.EarlyStopping(patience=2,restore_best_weights=True)])
model.save(OUT/'plant_disease.keras'); (OUT/'plant_disease_labels.json').write_text(json.dumps(labels,indent=2)); print('Saved MobileNetV2 model and labels to models/.')
