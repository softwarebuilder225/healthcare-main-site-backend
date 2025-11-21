
from split_ie import split_ie
from common.models.api_models import StandardResponse, ResponseStatus


def make_sentences(input_text, delimiter):
    try:
        """Processes the given text, splitting it into statements based on the detected bullet type."""
        split_sentences = input_text.split(delimiter)
        split_sentences = [line.strip() for line in split_sentences if line.strip() != '']

        return { "status": "SUCCESS" }, split_sentences
  
    except Exception as e:
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Failed to split sentences: {str(e)}",
            data=None
        )

def make_split_criteria_list_dic(nct_id, version_id, inclusion_criteria_sentences, exclusion_criteria_sentences):
        common_keys = {
                'nct_id'            : nct_id,
                'version_id'        : version_id,
        }        
        
        split_criteria_list = []

        in_criteria_out = []
        for index, inclusion_criteria_sentence in enumerate(inclusion_criteria_sentences):
            incl_criteria = {
                'criteria_type'     : 'inclusion',
                'criteria_id'       : index+1,
		        'criteria_text'     : inclusion_criteria_sentence[0],			
		        'criteria_weight'   : inclusion_criteria_sentence[1],
            }
            in_criteria_out.append(incl_criteria.copy())
            incl_criteria.update(common_keys)
            split_criteria_list.append(incl_criteria)

        ex_criteria_out = []
        for index, exclusion_criteria_sentence in enumerate(exclusion_criteria_sentences):
            excl_criteria = {
                'criteria_type'     : 'exclusion',
                "criteria_id"       : index+1,
		        'criteria_text'     : exclusion_criteria_sentence[0],			
		        "criteria_weight"   : exclusion_criteria_sentence[1],
            }
            ex_criteria_out.append(excl_criteria.copy())
            excl_criteria.update(common_keys)
            split_criteria_list.append(excl_criteria)

        return split_criteria_list

def split_criteria_run(nct_id, version_id, source_criteria, delimiter):
    try:
        print(f"NOTE: Splitting Criteria for nct_id: {nct_id}, version_id: {version_id} ")

        inclusion_criteria, exclusion_criteria = split_ie(source_criteria)

        print("splitted inclusion and exclusion text")

        in_return_msg, inclusion_criteria_sentences = make_sentences(inclusion_criteria, delimiter)
        ex_return_msg, exclusion_criteria_sentences = make_sentences(exclusion_criteria, delimiter)

        print("sentences splitted")

        if in_return_msg.get('status') != 'SUCCESS':
            return in_return_msg, {}
        if ex_return_msg.get('status') != 'SUCCESS':
            return ex_return_msg, {}

        # Assign an initial weight of 1 when splitting criteria
        inclusion_criteria_sentences = [(row, 1) for row in inclusion_criteria_sentences]
        exclusion_criteria_sentences = [(row, 1) for row in exclusion_criteria_sentences]

        split_criteria_list = make_split_criteria_list_dic(nct_id, version_id, inclusion_criteria_sentences, exclusion_criteria_sentences)
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Smart Match Criteria Ran Successfully",
            data=split_criteria_list
        )

    except Exception as e:
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Failed to split sentences: {str(e)}",
            data=None
        )
