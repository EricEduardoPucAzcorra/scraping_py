import csv

input_file = 'file-all-renta.csv'
output_file = 'file_all_rentas_formato_ok.csv'

with open(input_file, 'r', encoding='utf-8') as fin, open(output_file, 'w', encoding='utf-8', newline='') as fout:
    reader = csv.reader(fin, delimiter=';')
    writer = csv.writer(fout, delimiter=';', quoting=csv.QUOTE_ALL)

    for row in reader:
        writer.writerow(row)

print("✅ Archivo corregido con campos entrecomillados guardado como:", output_file)
